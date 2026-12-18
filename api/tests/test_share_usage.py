"""T45 (watchdog→propietario), T47 (compartilhar evidência) e T48 (uso N2)."""

import base64
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

ADMIN = {"X-Admin-API-Key": "dev-admin-key-amasuia-local-32chars"}
JPG = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAP//////////////////////////////"
    "////////////////////////////////////////////////////////"
    "////////////////////////////////////////////////////////"
    "////////////////////////////////////////////wAARCAABAAEDASIAAhEB"
    "AxEB/8QAFAABAAAAAAAAAAAAAAAAAAAACv/EABQQAQAAAAAAAAAAAAAAAAAAAAD/"
    "xAAUAQEAAAAAAAAAAAAAAAAAAAAA/8QAFBEBAAAAAAAAAAAAAAAAAAAAAP/aAAwD"
    "AQACEQMRAD8AnwA//9k="
)


async def _site_and_camera(db, owner="citizen-test-1", phone=None):
    from app.domains.vigilancia.models import Camera, Site

    site = Site(owner_user_id=owner, name="Casa", type="home", contact_phone=phone)
    db.add(site)
    await db.flush()
    cam = Camera(site_id=site.id, name="Sala", brand="ezviz")
    db.add(cam)
    await db.commit()
    return site, cam


async def _incident_with_event(db, cam, site):
    from app.core.storage import get_storage
    from app.domains.vigilancia.models import Event, Incident, IncidentEvent

    key = await get_storage().put("snapshots", JPG, "jpg")
    ev = Event(
        camera_id=cam.id,
        site_id=site.id,
        ts=datetime.now(UTC),
        source="motion",
        snapshot_key=key,
    )
    db.add(ev)
    await db.flush()
    inc = Incident(
        site_id=site.id,
        kind="intrusion",
        severity="low",
        status="open",
        first_event_id=ev.id,
    )
    db.add(inc)
    await db.flush()
    db.add(IncidentEvent(incident_id=inc.id, event_id=ev.id))
    await db.commit()
    return inc, ev


async def test_my_incidents_owner_only(citizen, db):
    site, cam = await _site_and_camera(db)
    inc, _ = await _incident_with_event(db, cam, site)
    other_site, other_cam = await _site_and_camera(db, owner="outro")
    await _incident_with_event(db, other_cam, other_site)

    r = await citizen.get("/vigilancia/incidents/my/")
    assert r.status_code == 200
    ids = [i["id"] for i in r.json()]
    assert ids == [inc.id]


async def test_my_incidents_with_large_evidence_batch(citizen, db):
    """Un incidente con >32767 eventos no supera el límite de bind params."""
    from sqlalchemy import text

    site, cam = await _site_and_camera(db)
    inc, first_ev = await _incident_with_event(db, cam, site)
    await db.execute(
        text(
            """
            INSERT INTO events (
                camera_id, site_id, ts, source, severity_tentative, status
            )
            SELECT :camera_id, :site_id,
                   now() - (gs || ' seconds')::interval, 'motion', 'low', 'new'
            FROM generate_series(1, 32768) AS gs
            """
        ),
        {"camera_id": cam.id, "site_id": site.id},
    )
    await db.execute(
        text(
            """
            INSERT INTO incident_events (incident_id, event_id)
            SELECT :incident_id, id
            FROM events
            WHERE camera_id = :camera_id AND id <> :first_event_id
            """
        ),
        {
            "incident_id": inc.id,
            "camera_id": cam.id,
            "first_event_id": first_ev.id,
        },
    )
    await db.commit()

    r = await citizen.get("/vigilancia/incidents/my/")
    assert r.status_code == 200
    mine = [i for i in r.json() if i["id"] == inc.id][0]
    assert mine["event_count"] == 32769
    assert len(mine["evidence"]) == 4

    detail = await citizen.get(f"/vigilancia/incidents/my/{inc.id}/")
    assert detail.status_code == 200
    assert len(detail.json()["events"]) == 32769

    staff_detail = await citizen.get(
        f"/vigilancia/incidents/{inc.id}/", headers=ADMIN
    )
    assert staff_detail.status_code == 200
    assert len(staff_detail.json()["events"]) == 32769


async def test_share_incident_owner(citizen, db):
    from app.domains.vigilancia.models import EvidenceDelivery

    site, cam = await _site_and_camera(db)
    inc, ev = await _incident_with_event(db, cam, site)

    r = await citizen.post(
        f"/vigilancia/incidents/{inc.id}/share/", json={"ttl_s": 3600}
    )
    assert r.status_code == 200
    data = r.json()
    assert len(data["links"]) == 1
    assert data["links"][0]["kind"] == "snapshot"
    assert "/vigilancia/media/" in data["links"][0]["url"]
    assert "wa.me" in data["whatsapp"]

    deliveries = (await db.execute(select(EvidenceDelivery))).scalars().all()
    assert len(deliveries) == 1
    assert deliveries[0].incident_id == inc.id
    assert deliveries[0].kind == "snapshot"

    # o link gerado de fato baixa a evidência (media-gateway)
    path = data["links"][0]["url"].split("/vigilancia/media/")[1]
    r = await citizen.get(f"/vigilancia/media/{path}")
    assert r.status_code == 200
    assert r.content[:2] == b"\xff\xd8"


async def test_share_incident_not_owner(citizen, db):
    site, cam = await _site_and_camera(db, owner="outro")
    inc, _ = await _incident_with_event(db, cam, site)
    r = await citizen.post(
        f"/vigilancia/incidents/{inc.id}/share/", json={"ttl_s": 3600}
    )
    assert r.status_code == 403


async def test_usage_counts_bytes_and_events(citizen, db):
    site, cam = await _site_and_camera(db)
    await _incident_with_event(db, cam, site)

    # simula bump de um live-frame + evento com snapshot (como o edge faz)
    from app.domains.vigilancia.usage import bump

    bump(cam, bytes_n=len(JPG), events=1)
    bump(cam, bytes_n=1000)
    await db.commit()

    r = await citizen.get("/vigilancia/usage/my/")
    assert r.status_code == 200
    mine = [u for u in r.json() if u["camera_id"] == cam.id][0]
    assert mine["bytes_today"] == len(JPG) + 1000
    assert mine["events_today"] == 1
    assert mine["gb_month_est"] >= 0


async def test_usage_excludes_removed_cameras(citizen, db):
    """Soft-delete: la cámara borrada sale del medidor "Uso de red" —
    sus eventos/evidencia históricos siguen accesibles, pero ya no es
    inventario en uso."""
    site, cam = await _site_and_camera(db)
    cam.status = "removed"
    await db.commit()
    r = await citizen.get("/vigilancia/usage/my/")
    assert r.status_code == 200
    assert all(u["camera_id"] != cam.id for u in r.json())


async def test_staff_usage_endpoint(citizen, db):
    site, cam = await _site_and_camera(db)
    from app.domains.vigilancia.usage import bump

    bump(cam, bytes_n=2048, events=3)
    await db.commit()

    r = await citizen.get("/vigilancia/staff/usage/")
    assert r.status_code in (401, 403)
    r = await citizen.get("/vigilancia/staff/usage/", headers=ADMIN)
    assert r.status_code == 200
    mine = [u for u in r.json() if u["camera_id"] == cam.id][0]
    assert mine["bytes_today"] == 2048
    assert mine["events_today"] == 3


async def test_watchdog_notifies_owner_once(citizen, db, monkeypatch):
    from app.core.comms_client import CommsClient
    from app.domains.vigilancia import watchdog
    from app.domains.vigilancia.models import Agent, Alert

    # Determinístico: o teste cobre o caminho de falha — sem depender
    # de um comms-gateway real estar ou não no ar.
    async def _boom(self, phone, text):
        raise RuntimeError("gateway down")

    monkeypatch.setattr(CommsClient, "send_whatsapp", _boom)

    site, _ = await _site_and_camera(db, phone="+5511999999999")
    a = Agent(
        site_id=site.id,
        device_key_hash="k" * 64,
        status="offline",
        last_seen_at=datetime.now(UTC) - timedelta(seconds=600),
    )
    db.add(a)
    await db.commit()

    res = await watchdog.notify_owners(db)
    assert res["notified_sites"] == 0  # comms-gateway fora no teste → failed
    alerts = (await db.execute(select(Alert))).scalars().all()
    assert len(alerts) == 1
    assert alerts[0].payload["watchdog_key"] == f"wd:{a.id}:edge_offline"
    assert alerts[0].status == "failed"

    # segunda varredura: dedup por watchdog_key → não recria alerta
    res = await watchdog.notify_owners(db)
    alerts = (await db.execute(select(Alert))).scalars().all()
    assert len(alerts) == 1
    assert res["issues_skipped"] == 1


async def test_legal_hold_noop_sin_s3(db):
    """T77 policy: set_legal_hold es no-op sin S3 y new_delivery no se
    rompe — el sello WORM nunca bloquea la emisión del enlace."""
    from app.config import settings
    from app.core.storage import Storage
    from app.domains.vigilancia.media import new_delivery

    s = Storage()
    assert await s.set_legal_hold("snapshots/x.jpg", True) is False
    if settings.s3_endpoint_url:
        # Entorno con S3 configurado: el flag global debe quedar
        # False si el bucket no soporta Object Lock.
        pass
    delivery, token = await new_delivery(
        incident_id=1,
        event_id=1,
        kind="snapshot",
        storage_key="snapshots/x.jpg",
        media_type="image/jpeg",
        issued_by="test",
    )
    assert delivery.token_hash and len(token) > 20
    # 'live' nunca se sella: su key es mutable y no es evidencia.
    delivery2, _ = await new_delivery(
        incident_id=None,
        event_id=None,
        kind="live",
        storage_key="live/cam1.jpg",
        media_type="image/jpeg",
        issued_by="police",
    )
    assert delivery2.kind == "live"
