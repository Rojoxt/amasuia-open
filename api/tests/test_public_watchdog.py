"""T39 (cámaras públicas opt-in) y T42 (watchdog de flota)."""

import base64
from datetime import UTC, datetime, timedelta

ADMIN = {"X-Admin-API-Key": "dev-admin-key-amasuia-local-32chars"}


async def _site_and_camera(client, db, owner="citizen-test-1"):
    from app.domains.vigilancia.models import Camera, Site

    site = Site(owner_user_id=owner, name="Casa", type="home")
    db.add(site)
    await db.flush()
    cam = Camera(site_id=site.id, name="Plaza", brand="ezviz")
    db.add(cam)
    await db.commit()
    return site, cam


async def _event_with_snapshot(db, cam, site, days_ago=0):
    from app.domains.vigilancia.models import Event

    # JPEG mínimo válido (1x1)
    jpg = base64.b64decode(
        "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAP//////////////////////////////"
        "////////////////////////////////////////////////////////"
        "////////////////////////////////////////////////////////"
        "////////////////////////////////////////////wAARCAABAAEDASIAAhEB"
        "AxEB/8QAFAABAAAAAAAAAAAAAAAAAAAACv/EABQQAQAAAAAAAAAAAAAAAAAAAAD/"
        "xAAUAQEAAAAAAAAAAAAAAAAAAAAA/8QAFBEBAAAAAAAAAAAAAAAAAAAAAP/aAAwD"
        "AQACEQMRAD8AnwA//9k="
    )
    from app.core.storage import get_storage

    key = await get_storage().put("snapshots", jpg, "jpg")
    ev = Event(
        camera_id=cam.id,
        site_id=site.id,
        ts=datetime.now(UTC) - timedelta(days=days_ago),
        source="motion",
        snapshot_key=key,
    )
    db.add(ev)
    await db.commit()
    return ev


async def test_public_camera_opt_in_flow(citizen, db):
    site, cam = await _site_and_camera(citizen, db)
    r = await citizen.patch(f"/vigilancia/cameras/{cam.id}/", json={"is_public": True})
    assert r.status_code == 200
    assert r.json()["is_public"] is True

    r = await citizen.get("/vigilancia/public/cameras/")
    assert r.status_code == 200
    assert any(c["id"] == cam.id for c in r.json())


async def test_public_snapshot_requires_opt_in(citizen, db):
    site, cam = await _site_and_camera(citizen, db)
    await _event_with_snapshot(db, cam, site)
    # sin opt-in → 404 aunque haya snapshot
    r = await citizen.get(f"/vigilancia/public/cameras/{cam.id}/snapshot/")
    assert r.status_code == 404


async def test_public_snapshot_serves_jpeg(citizen, db):
    site, cam = await _site_and_camera(citizen, db)
    await _event_with_snapshot(db, cam, site)
    await citizen.patch(f"/vigilancia/cameras/{cam.id}/", json={"is_public": True})
    r = await citizen.get(f"/vigilancia/public/cameras/{cam.id}/snapshot/")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/jpeg"
    assert r.content[:2] == b"\xff\xd8"


async def test_watchdog_marks_stale_agent_offline(citizen, db):
    from app.domains.vigilancia import watchdog
    from app.domains.vigilancia.models import Agent

    site, _ = await _site_and_camera(citizen, db)
    a = Agent(
        site_id=site.id,
        device_key_hash="k" * 64,
        status="online",
        last_seen_at=datetime.now(UTC) - timedelta(seconds=400),
    )
    db.add(a)
    await db.commit()
    res = await watchdog.sweep(db)
    assert res["went_offline"] == 1
    await db.refresh(a)
    assert a.status == "offline"


async def test_fleet_detects_muted_camera(citizen, db):
    from app.domains.vigilancia import watchdog
    from app.domains.vigilancia.models import Agent

    site, cam = await _site_and_camera(citizen, db)
    await _event_with_snapshot(db, cam, site, days_ago=5)
    a = Agent(
        site_id=site.id,
        device_key_hash="z" * 64,
        status="online",
        last_seen_at=datetime.now(UTC),
    )
    db.add(a)
    await db.commit()
    fleet = await watchdog.assess_fleet(db)
    mine = [f for f in fleet if f["agent_id"] == a.id][0]
    kinds = {i["kind"] for i in mine["issues"]}
    assert "camera_muted" in kinds
    assert mine["healthy"] is False


async def test_fleet_detects_stale_pending_clip(citizen, db):
    from app.domains.vigilancia import watchdog
    from app.domains.vigilancia.models import Agent, PendingClip

    site, cam = await _site_and_camera(citizen, db)
    # evento reciente → la cámara no está "muda"; el único issue debe
    # venir del clip huérfano
    await _event_with_snapshot(db, cam, site)
    a = Agent(
        site_id=site.id,
        device_key_hash="y" * 64,
        status="online",
        last_seen_at=datetime.now(UTC),
    )
    db.add(a)
    db.add(
        PendingClip(
            camera_id=cam.id,
            ts=datetime.now(UTC) - timedelta(hours=30),
            clip_key="clips/huerfano.mp4",
            created_at=datetime.now(UTC) - timedelta(hours=30),
        )
    )
    # clip fresco (<24h) NO debe disparar la alerta
    db.add(
        PendingClip(
            camera_id=cam.id,
            ts=datetime.now(UTC),
            clip_key="clips/reciente.mp4",
        )
    )
    await db.commit()
    fleet = await watchdog.assess_fleet(db)
    mine = [f for f in fleet if f["agent_id"] == a.id][0]
    issue = [i for i in mine["issues"] if i["kind"] == "pending_clip_stale"]
    assert len(issue) == 1
    assert "1 clip(s)" in issue[0]["detail"]


async def test_fleet_ignores_stale_clip_when_agent_offline(citizen, db):
    from app.domains.vigilancia import watchdog
    from app.domains.vigilancia.models import Agent, PendingClip

    site, cam = await _site_and_camera(citizen, db)
    a = Agent(
        site_id=site.id,
        device_key_hash="x" * 64,
        status="offline",
        last_seen_at=datetime.now(UTC) - timedelta(seconds=400),
    )
    db.add(a)
    db.add(
        PendingClip(
            camera_id=cam.id,
            ts=datetime.now(UTC) - timedelta(hours=30),
            clip_key="clips/huerfano.mp4",
            created_at=datetime.now(UTC) - timedelta(hours=30),
        )
    )
    await db.commit()
    fleet = await watchdog.assess_fleet(db)
    mine = [f for f in fleet if f["agent_id"] == a.id][0]
    kinds = {i["kind"] for i in mine["issues"]}
    # offline ya es issue propio; el clip huérfano no agrega ruido
    assert "edge_offline" in kinds
    assert "pending_clip_stale" not in kinds


async def test_fleet_endpoint_staff_only(citizen):
    r = await citizen.get("/vigilancia/staff/fleet/")
    assert r.status_code in (401, 403)
    r = await citizen.get("/vigilancia/staff/fleet/", headers=ADMIN)
    assert r.status_code == 200


async def test_fleet_distinguishes_unlinked_from_offline(citizen, db):
    """El 401-loop de prod: edge offline + stale_key_seen_at posterior
    al último heartbeat → edge_unlinked (re-pareo), no edge_offline."""
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import select

    from app.domains.vigilancia import watchdog
    from app.domains.vigilancia.models import Agent

    r = await citizen.post(
        "/vigilancia/sites/",
        json={"name": "UnlinkTest", "type": "home", "lat": -12.0, "lon": -77.0},
    )
    site_id = r.json()["id"]
    r = await citizen.post(
        f"/vigilancia/agents/register/?site_id={site_id}", json={"kind": "box"}
    )
    agent_id = r.json()["agent_id"]
    a = (await db.execute(select(Agent).where(Agent.id == agent_id))).scalar_one()
    a.status = "offline"
    a.last_seen_at = datetime.now(UTC) - timedelta(hours=2)
    a.stale_key_seen_at = datetime.now(UTC) - timedelta(minutes=3)
    await db.commit()

    fleet = await watchdog.assess_fleet(db)
    mine = [f for f in fleet if f["agent_id"] == agent_id][0]
    kinds = [i["kind"] for i in mine["issues"]]
    assert "edge_unlinked" in kinds
    assert "edge_offline" not in kinds

    # Limpieza automática: un heartbeat bueno posterior (last_seen_at
    # más reciente que los intentos con key muerta) apaga el aviso.
    a.last_seen_at = datetime.now(UTC)
    a.status = "online"
    await db.commit()
    fleet = await watchdog.assess_fleet(db)
    mine = [f for f in fleet if f["agent_id"] == agent_id][0]
    assert "edge_unlinked" not in [i["kind"] for i in mine["issues"]]


async def test_fleet_provisioning_grace_no_false_offline(citizen, db):
    """Un agente recién creado que aún no conecta está en instalación
    normal — no debe generar edge_offline ni WhatsApp de alarma durante
    la ventana de aprovisionamiento (falso positivo observado en prod
    durante el primer pairing)."""
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import select

    from app.domains.vigilancia import watchdog
    from app.domains.vigilancia.models import Agent

    r = await citizen.post(
        "/vigilancia/sites/",
        json={"name": "GraceTest", "type": "home", "lat": -12.0, "lon": -77.0},
    )
    site_id = r.json()["id"]
    r = await citizen.post(
        f"/vigilancia/agents/register/?site_id={site_id}", json={"kind": "box"}
    )
    agent_id = r.json()["agent_id"]
    a = (await db.execute(select(Agent).where(Agent.id == agent_id))).scalar_one()
    # nunca vio heartbeat, recién creado → dentro de la gracia
    assert a.last_seen_at is None
    a.status = "provisioning"
    await db.commit()

    fleet = await watchdog.assess_fleet(db)
    mine = [f for f in fleet if f["agent_id"] == agent_id][0]
    kinds = [i["kind"] for i in mine["issues"]]
    assert "edge_offline" not in kinds

    # vencida la gracia sí alerta — la instalación quedó abandonada
    a.created_at = datetime.now(UTC) - timedelta(
        seconds=watchdog.PROVISIONING_GRACE_S + 60
    )
    await db.commit()
    fleet = await watchdog.assess_fleet(db)
    mine = [f for f in fleet if f["agent_id"] == agent_id][0]
    kinds = [i["kind"] for i in mine["issues"]]
    assert "edge_offline" in kinds


async def test_fleet_unlinked_no_grace(citizen, db):
    """El 401-loop (key retirada) alerta desde el minuto 0 aunque el
    agente nunca haya conectado — ese edge no se recupera solo."""
    from datetime import UTC, datetime

    from sqlalchemy import select

    from app.domains.vigilancia import watchdog
    from app.domains.vigilancia.models import Agent

    r = await citizen.post(
        "/vigilancia/sites/",
        json={"name": "UnlinkGrace", "type": "home", "lat": -12.0, "lon": -77.0},
    )
    site_id = r.json()["id"]
    r = await citizen.post(
        f"/vigilancia/agents/register/?site_id={site_id}", json={"kind": "box"}
    )
    agent_id = r.json()["agent_id"]
    a = (await db.execute(select(Agent).where(Agent.id == agent_id))).scalar_one()
    a.stale_key_seen_at = datetime.now(UTC)
    await db.commit()

    fleet = await watchdog.assess_fleet(db)
    mine = [f for f in fleet if f["agent_id"] == agent_id][0]
    kinds = [i["kind"] for i in mine["issues"]]
    assert "edge_unlinked" in kinds
