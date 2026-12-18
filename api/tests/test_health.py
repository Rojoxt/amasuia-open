async def test_health(client):
    r = await client.get("/health")
    assert r.status_code == 200
    assert r.json()["service"] == "amasuia-api"


async def test_ready(client):
    r = await client.get("/ready")
    assert r.status_code == 200
    assert r.json()["checks"]["db"] == "ok"
    assert r.json()["checks"]["redis"] == "ok"


def test_realtime_ws_rejects_missing_and_invalid_token() -> None:
    """El WS realtime exige token staff válido (fix: antes aceptaba cualquier
    string no vacío → fuga cross-tenant de incidentes)."""
    import pytest
    from fastapi.testclient import TestClient
    from starlette.websockets import WebSocketDisconnect

    from app.main import app

    tc = TestClient(app)
    with pytest.raises(WebSocketDisconnect):
        with tc.websocket_connect("/vigilancia/realtime/"):
            pass
    with pytest.raises(WebSocketDisconnect):
        with tc.websocket_connect("/vigilancia/realtime/?token=falso"):
            pass


def test_realtime_ws_accepts_admin_key(monkeypatch) -> None:
    """La admin key (dev/ops) es token staff válido para el WS.

    `get_redis` se parchea porque el singleton queda atado al loop de
    pytest-asyncio y TestClient corre la app en otro loop."""
    import os

    import redis.asyncio as aioredis
    from fastapi.testclient import TestClient

    from app.config import settings
    from app.domains.vigilancia import realtime
    from app.main import app

    monkeypatch.setattr(
        realtime,
        "get_redis",
        lambda: aioredis.from_url(settings.redis_url, decode_responses=True),
    )
    tc = TestClient(app)
    key = os.environ["ADMIN_API_KEY"]
    with tc.websocket_connect(f"/vigilancia/realtime/?token={key}"):
        pass


def test_realtime_ws_delivers_published_message(monkeypatch) -> None:
    """Regresión prod 2026-11-17: `get_redis` usa decode_responses=True
    → pubsub `data` ya es str; `.decode()` lanzaba AttributeError, el
    handler moría y el WS se cerraba sin close frame en el PRIMER
    incidente publicado — realtime estaba 100% roto en prod."""
    import json
    import os
    import time

    import redis
    import redis.asyncio as aioredis
    from fastapi.testclient import TestClient

    from app.config import settings
    from app.domains.vigilancia import realtime
    from app.main import app

    monkeypatch.setattr(
        realtime,
        "get_redis",
        lambda: aioredis.from_url(settings.redis_url, decode_responses=True),
    )
    tc = TestClient(app)
    key = os.environ["ADMIN_API_KEY"]
    with tc.websocket_connect(f"/vigilancia/realtime/?token={key}") as ws:
        time.sleep(1.0)  # dejar que el pubsub.subscribe complete
        r = redis.Redis.from_url(settings.redis_url, decode_responses=True)
        r.publish(
            realtime.CHANNEL,
            json.dumps({"type": "incident.new", "incident_id": 999999}),
        )
        msg = ws.receive_text()
        assert "incident.new" in msg
        assert "999999" in msg


async def test_ws_scope_site_visibility(db) -> None:
    """Scope por distrito del WS (N6): la autoridad solo recibe
    incidentes de sitios municipal_opt_in en sus distritos —
    fail-closed igual que el REST."""
    from app.domains.vigilancia import realtime
    from app.domains.vigilancia.models import Site

    opted = Site(
        name="sim-ws-opted",
        owner_user_id="u-ws",
        type="home",
        district_code="211101",
        municipal_opt_in=True,
    )
    no_optin = Site(
        name="sim-ws-nooptin",
        owner_user_id="u-ws",
        type="home",
        district_code="211101",
        municipal_opt_in=False,
    )
    other_dist = Site(
        name="sim-ws-other",
        owner_user_id="u-ws",
        type="home",
        district_code="150101",
        municipal_opt_in=True,
    )
    db.add_all([opted, no_optin, other_dist])
    await db.commit()

    districts = frozenset({"211101"})
    cache: dict[int, bool] = {}
    # opted-in + distrito correcto → visible
    assert await realtime._site_visible_to_districts(db, opted.id, districts, cache)
    # mismo distrito pero SIN opt-in municipal → oculto
    assert not await realtime._site_visible_to_districts(
        db, no_optin.id, districts, cache
    )
    # opt-in pero OTRO distrito → oculto
    assert not await realtime._site_visible_to_districts(
        db, other_dist.id, districts, cache
    )
    # sitio inexistente y site_id None → fail-closed
    assert not await realtime._site_visible_to_districts(
        db, 999999999, districts, cache
    )
    assert not await realtime._site_visible_to_districts(db, None, districts, cache)
    # scope vacío (autoridad sin distritos) → nada visible
    assert not await realtime._site_visible_to_districts(db, opted.id, frozenset(), {})


async def test_ws_authority_districts_unions_claims_and_db(db) -> None:
    """_authority_districts une claims JWT + StaffDistrict en BD —
    misma regla que _resolve_scope del REST."""
    from app.domains.vigilancia import realtime
    from app.domains.vigilancia.models import StaffDistrict

    sub = "u-ws-districts"
    db.add(StaffDistrict(user_sub=sub, district_code="150101"))
    await db.commit()
    claims = {"sub": sub, "districts": ["211101"]}
    districts = await realtime._authority_districts(db, claims)
    assert districts == frozenset({"211101", "150101"})
    # sin claims ni filas → vacío (fail-closed)
    assert await realtime._authority_districts(db, {"sub": "nadie"}) == frozenset()
