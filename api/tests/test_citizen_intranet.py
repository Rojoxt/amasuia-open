"""Intranet ciudadana: live-frame propio, evidencia, reporte, soporte."""

import base64
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

JPG = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAP//////////////////////////////"
    "////////////////////////////////////////////////////////"
    "////////////////////////////////////////////////////////"
    "////////////////////////////////////////////wAARCAABAAEDASIAAhEB"
    "AxEB/8QAFAABAAAAAAAAAAAAAAAAAAAACv/EABQQAQAAAAAAAAAAAAAAAAAAAAD/"
    "xAAUAQEAAAAAAAAAAAAAAAAAAAAA/8QAFBEBAAAAAAAAAAAAAAAAAAAAAP/aAAwD"
    "AQACEQMRAD8AnwA//9k="
)


async def _site_and_camera(db, owner="citizen-test-1"):
    from app.domains.vigilancia.models import Camera, Site

    site = Site(owner_user_id=owner, name="Casa", type="home")
    db.add(site)
    await db.flush()
    cam = Camera(site_id=site.id, name="Sala", brand="ezviz")
    db.add(cam)
    await db.commit()
    return site, cam


async def _event_with_snapshot(db, cam, site):
    from app.core.storage import get_storage
    from app.domains.vigilancia.models import Event

    key = await get_storage().put("snapshots", JPG, "jpg")
    ev = Event(
        camera_id=cam.id,
        site_id=site.id,
        ts=datetime.now(UTC),
        source="motion",
        snapshot_key=key,
    )
    db.add(ev)
    await db.commit()
    return ev


async def test_citizen_live_frame_owner(citizen, db):
    _, cam = await _site_and_camera(db)
    cam.caps = {"live_frame_at": datetime.now(UTC).isoformat()}
    await db.commit()
    await get_storage_put(cam.id)
    r = await citizen.get(f"/vigilancia/cameras/{cam.id}/live/")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/jpeg"
    assert r.content[:2] == b"\xff\xd8"


async def test_citizen_live_frame_expired(citizen, db):
    _, cam = await _site_and_camera(db)
    cam.caps = {"live_frame_at": (datetime.now(UTC) - timedelta(minutes=5)).isoformat()}
    await db.commit()
    await get_storage_put(cam.id)
    response = await citizen.get(f"/vigilancia/cameras/{cam.id}/live/")
    assert response.status_code == 404


async def get_storage_put(cam_id):
    from app.core.storage import get_storage

    await get_storage().put_at(f"live/cam{cam_id}.jpg", JPG)


async def test_citizen_live_frame_not_owner(citizen, db):
    _, cam = await _site_and_camera(db, owner="outro")
    await get_storage_put(cam.id)
    r = await citizen.get(f"/vigilancia/cameras/{cam.id}/live/")
    assert r.status_code == 403


async def test_my_events_feed(citizen, db):
    site, cam = await _site_and_camera(db)
    ev = await _event_with_snapshot(db, cam, site)
    r = await citizen.get("/vigilancia/events/my/")
    assert r.status_code == 200
    mine = [e for e in r.json() if e["id"] == ev.id][0]
    assert mine["has_snapshot"] is True
    assert mine["camera_name"] == "Sala"


async def test_my_event_media_owner_and_403(citizen, db):
    site, cam = await _site_and_camera(db)
    ev = await _event_with_snapshot(db, cam, site)
    r = await citizen.get(f"/vigilancia/events/{ev.id}/media/snapshot/")
    assert r.status_code == 200
    assert r.content[:2] == b"\xff\xd8"

    other_site, other_cam = await _site_and_camera(db, owner="outro")
    ev2 = await _event_with_snapshot(db, other_cam, other_site)
    r = await citizen.get(f"/vigilancia/events/{ev2.id}/media/snapshot/")
    assert r.status_code == 403


async def test_citizen_report_requires_verified_phone(citizen, db):
    await _site_and_camera(db)
    response = await citizen.post(
        "/vigilancia/incidents/report/", json={"description": "Reporte de prueba"}
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "verifica tu teléfono antes de reportar"


@pytest.mark.usefixtures("verified_report_phone")
async def test_citizen_report_creates_incident(citizen, db):
    site, _ = await _site_and_camera(db)
    r = await citizen.post(
        "/vigilancia/incidents/report/",
        json={"description": "persona rara merodeando la puerta"},
    )
    assert r.status_code == 200
    assert r.json()["status"] == "open"
    r = await citizen.get("/vigilancia/incidents/my/")
    assert any(i["kind"] == "citizen_report" for i in r.json())


async def test_my_incident_detail_owner_and_403(citizen, db):
    from app.domains.vigilancia.models import Incident, IncidentEvent

    site, cam = await _site_and_camera(db)
    ev = await _event_with_snapshot(db, cam, site)
    inc = Incident(
        site_id=site.id,
        kind="motion",
        severity="low",
        status="open",
        first_event_id=ev.id,
    )
    db.add(inc)
    await db.flush()
    db.add(IncidentEvent(incident_id=inc.id, event_id=ev.id))
    await db.commit()

    r = await citizen.get(f"/vigilancia/incidents/my/{inc.id}/")
    assert r.status_code == 200
    detail = r.json()
    assert detail["id"] == inc.id
    assert detail["events"][0]["has_snapshot"] is True
    assert detail["events"][0]["camera_name"] == "Sala"
    # nunca exponer storage keys al cliente
    assert "snapshot_key" not in detail["events"][0]

    other_site, _ = await _site_and_camera(db, owner="outro")
    inc2 = Incident(site_id=other_site.id, kind="motion", status="open")
    db.add(inc2)
    await db.commit()
    r = await citizen.get(f"/vigilancia/incidents/my/{inc2.id}/")
    assert r.status_code == 403


async def test_support_ticket_stored(citizen, db):
    r = await citizen.post(
        "/vigilancia/support/",
        json={
            "category": "soporte",
            "subject": "mi cámara no prende",
            "message": "la EZVIZ parpadea y no conecta desde ayer",
            "nombre": "Vecino Piloto",
            "email": "vecino.piloto@tectopia.lat",
        },
    )
    assert r.status_code == 200
    from app.domains.vigilancia.models import ContactRequest

    rows = (await db.execute(select(ContactRequest))).scalars().all()
    assert rows[0].organizacion == "soporte:soporte"
    assert "mi cámara no prende" in rows[0].mensaje
    assert rows[0].user_sub is not None


async def test_my_tickets_lists_own(citizen, db):
    await citizen.post(
        "/vigilancia/support/",
        json={
            "category": "instalacion",
            "subject": "agregar segunda cámara",
            "message": "quiero cubrir el patio trasero también",
            "nombre": "Vecino Piloto",
            "email": "vecino@x.com",
        },
    )
    r = await citizen.get("/vigilancia/support/my/")
    assert r.status_code == 200
    tickets = r.json()
    mine = [t for t in tickets if t["subject"] == "agregar segunda cámara"]
    assert mine and mine[0]["category"] == "instalacion"
    assert mine[0]["status"] == "new"
    # un ticket de otro usuario no aparece
    from app.domains.vigilancia.models import ContactRequest

    db.add(ContactRequest(nombre="X", email="x@x.com", organizacion="soporte:soporte",
                          mensaje="[ajeno] no es mío", user_sub="otro-user"))
    await db.commit()
    r = await citizen.get("/vigilancia/support/my/")
    assert not any(t["subject"] == "ajeno" for t in r.json())


async def test_public_stats_measured(citizen, db):
    """Stats públicos = conteos reales de la DB, no marketing."""
    site, cam = await _site_and_camera(db)
    await _event_with_snapshot(db, cam, site)
    r = await citizen.get("/vigilancia/public/stats/")
    assert r.status_code == 200
    d = r.json()
    assert d["cameras_active"] >= 1
    assert d["events_processed"] >= 1
    assert "measured_at" in d


async def test_geo_suggest_private_ip_returns_null(citizen):
    """IP privada/test → null sin llamar al geocoder externo."""
    r = await citizen.get("/vigilancia/geo/suggest/")
    assert r.status_code == 200
    assert r.json() == {"lat": None, "lon": None, "source": None}


async def test_geo_suggest_via_forwarded_ip(citizen, monkeypatch):
    """IP pública → geocoder → lat/lon aproximados."""
    import json

    import httpx

    class _Resp:
        def json(self):
            return json.loads(
                '{"status":"success","lat":-12.04,"lon":-77.04,'
                '"city":"Lima","regionName":"Lima"}'
            )

    class _Client:
        def __init__(self, *a, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def get(self, url):
            assert "8.8.8.8" in url
            return _Resp()

    monkeypatch.setattr(httpx, "AsyncClient", _Client)
    r = await citizen.get(
        "/vigilancia/geo/suggest/", headers={"x-forwarded-for": "8.8.8.8, 1.1.1.1"}
    )
    assert r.status_code == 200
    d = r.json()
    assert d["source"] == "ip-geo"
    assert d["lat"] == -12.04
    assert d["city"] == "Lima"


async def test_site_requires_location_or_district(citizen):
    """Regla de producto T69: sitio sin geom ni district_code → 400."""
    r = await citizen.post(
        "/vigilancia/sites/", json={"name": "Sin mapa", "type": "home"}
    )
    assert r.status_code == 400
    r = await citizen.post(
        "/vigilancia/sites/",
        json={"name": "Con distrito", "type": "municipal", "district_code": "150101"},
    )
    assert r.status_code == 200
    r = await citizen.post(
        "/vigilancia/sites/",
        json={"name": "Con coords", "type": "home", "lat": -12.0, "lon": -77.0},
    )
    assert r.status_code == 200
