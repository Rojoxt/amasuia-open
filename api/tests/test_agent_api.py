"""T103: endpoints M2M /vigilancia/agent/* para agent-runtime (PolicIA)
y el session router del inbound WhatsApp."""

from datetime import UTC, datetime, timedelta

import pytest
from geoalchemy2 import WKTElement
from sqlalchemy import select

from app.config import settings
from app.domains.vigilancia.models import (
    Event,
    EvidenceRequest,
    ExternalInbound,
    Incident,
    Site,
    UserProfile,
    UserVerification,
)
from tests.test_evidence_requests import _as_user, _camera, _site_with_agent

TOKEN = "agent-token-test"
LIMA = {"latitude": -12.0464, "longitude": -77.0428}


@pytest.fixture(autouse=True)
def _agent_token(monkeypatch):
    monkeypatch.setattr(settings, "agent_service_token", TOKEN)


def _h(actor="wa:51982655425"):
    return {"X-Service-Token": TOKEN, "X-User-ID": actor}


async def _site(db, owner="citizen-test-1", opt_in=False, phone=None):
    site = Site(
        owner_user_id=owner,
        name="Casa",
        type="home",
        contact_phone=phone,
        municipal_opt_in=opt_in,
        municipal_opt_in_at=datetime.now(UTC) if opt_in else None,
        geom=WKTElement(f"POINT({LIMA['longitude']} {LIMA['latitude']})", srid=4326),
    )
    db.add(site)
    await db.flush()
    return site


async def _incident(db, site):
    from app.domains.vigilancia.models import Camera

    cam = Camera(site_id=site.id, name="Sala", brand="ezviz")
    db.add(cam)
    await db.flush()
    ev = Event(
        camera_id=cam.id,
        site_id=site.id,
        ts=datetime.now(UTC),
        source="test",
        objects=[],
    )
    db.add(ev)
    await db.flush()
    inc = Incident(
        site_id=site.id,
        geom=site.geom,
        kind="person",
        severity="high",
        first_event_id=ev.id,
        district_code=site.district_code,
    )
    db.add(inc)
    await db.commit()
    return inc


# ── Auth ─────────────────────────────────────────────────────────


async def test_sin_token_401(client):
    r = await client.get("/vigilancia/agent/incidents/")
    assert r.status_code == 401


async def test_token_config_vacio_503(client, monkeypatch):
    monkeypatch.setattr(settings, "agent_service_token", "")
    r = await client.get(
        "/vigilancia/agent/incidents/", headers={"X-Service-Token": "x"}
    )
    assert r.status_code == 503


# ── incidents ────────────────────────────────────────────────────


async def test_incidents_actor_anónimo_vacio(client, db):
    r = await client.get("/vigilancia/agent/incidents/", headers=_h("anonymous"))
    assert r.status_code == 200
    assert r.json()["items"] == []
    assert r.json()["verified"] is False


async def test_incidents_wa_resuelve_perfil(client, db):
    db.add(UserProfile(sub="citizen-test-1", phone="+51 982 655 425"))
    site = await _site(db, owner="citizen-test-1")
    await _incident(db, site)
    r = await client.get("/vigilancia/agent/incidents/", headers=_h())
    assert r.status_code == 200
    body = r.json()
    assert body["verified"] is True
    assert body["items"][0]["kind"] == "person"
    # Sin evidencia ni PII en el brief
    assert "evidence" not in body["items"][0]


async def test_incidents_otro_usuario_no_ve(client, db):
    site = await _site(db, owner="otro")
    await _incident(db, site)
    r = await client.get("/vigilancia/agent/incidents/", headers=_h())
    assert r.json()["items"] == []


# ── nearby (solo opted-in) ───────────────────────────────────────


async def test_nearby_solo_opted_in(client, db):
    s1 = await _site(db, owner="a", opt_in=True)
    s2 = await _site(db, owner="b", opt_in=False)
    await _incident(db, s1)
    await _incident(db, s2)
    r = await client.get(
        "/vigilancia/agent/nearby/",
        params={"lat": LIMA["latitude"], "lon": LIMA["longitude"], "radius": 1000},
        headers=_h("anonymous"),
    )
    assert r.status_code == 200
    items = r.json()["items"]
    assert len(items) == 1
    assert items[0]["site_name"] == "Casa"


# ── reports ──────────────────────────────────────────────────────


async def test_report_status_solo_reporter(client, db):
    req = EvidenceRequest(
        reporter_sub="wa:51982655425",
        lat=LIMA["latitude"],
        lon=LIMA["longitude"],
        radius_m=300,
        status="pending",
        expires_at=datetime.now(UTC),
    )
    db.add(req)
    await db.commit()
    ok = await client.get(f"/vigilancia/agent/reports/{req.id}/", headers=_h())
    assert ok.status_code == 200
    assert ok.json()["id"] == req.id
    other = await client.get(
        f"/vigilancia/agent/reports/{req.id}/", headers=_h("wa:51999999999")
    )
    assert other.status_code == 404


# ── evidence-requests ────────────────────────────────────────────


async def test_agent_evidence_request_crea(client, db):
    r = await client.post(
        "/vigilancia/agent/evidence-requests/",
        json={"lat": LIMA["latitude"], "lon": LIMA["longitude"], "note": "robo"},
        headers=_h(),
    )
    assert r.status_code == 201
    assert r.json()["created"] is True
    req = (await db.execute(select(EvidenceRequest))).scalar_one()
    assert req.reporter_sub == "wa:51982655425"
    assert req.reporter_phone == "51982655425"


RETRO_PATH = "/vigilancia/agent/evidence-requests/retro/"


def _retro_body():
    now = datetime.now(UTC)
    return {
        "lat": LIMA["latitude"],
        "lon": LIMA["longitude"],
        "class_hint": "car",
        "ts_from": (now - timedelta(hours=2)).isoformat(),
        "ts_to": (now - timedelta(hours=1)).isoformat(),
    }


async def _linked_reporter(db, *, sub="citizen-test-1", key="ab" * 32):
    phone = "+51982655425"
    db.add(
        UserProfile(
            sub=sub, phone=phone, phone_verified_at=datetime.now(UTC), pubkey=key
        )
    )
    db.add(
        UserVerification(
            user_sub=sub, kind="phone", status="approved", payload={"phone": phone}
        )
    )
    await db.commit()


async def test_whatsapp_retro_requires_consent_before_edge_delivery(citizen, db):
    await _linked_reporter(db)
    with _as_user("sjm-camera-owner"):
        site, edge = await _site_with_agent(citizen)
        await _camera(citizen, site)
        await _camera(citizen, site, "Cámara que rechaza")
    body = _retro_body()
    created = await citizen.post(RETRO_PATH, headers=_h(), json=body)
    assert created.status_code == 201
    request_id = created.json()["id"]
    assert created.json()["search_mode"] == "retro"
    repeated = await citizen.post(RETRO_PATH, headers=_h(), json=body)
    assert repeated.json()["id"] == request_id
    assert repeated.json()["created"] is False
    visible = await citizen.get("/vigilancia/evidence-requests/")
    assert any(row["id"] == request_id for row in visible.json())

    poll = "/vigilancia/edge/evidence-requests/"
    assert (await citizen.get(poll, headers=edge)).json()["requests"] == []
    with _as_user("sjm-camera-owner"):
        pending = await citizen.get("/vigilancia/evidence-requests/pending-consent/")
        orders_by_name = {
            item["camera_name"]: item["target_id"] for item in pending.json()
        }
        assert len(orders_by_name) == 2
        target = orders_by_name["cam"]
        response = await citizen.post(
            f"/vigilancia/evidence-requests/{target}/consent/", json={"approve": True}
        )
        assert response.status_code == 200
        rejected = orders_by_name["Cámara que rechaza"]
        response = await citizen.post(
            f"/vigilancia/evidence-requests/{rejected}/consent/",
            json={"approve": False},
        )
        assert response.status_code == 200
    orders = (await citizen.get(poll, headers=edge)).json()["requests"]
    assert len(orders) == 1
    assert orders[0]["reporter_pubkey"] == "ab" * 32
    assert orders[0]["class_hint"] == "car"
    status_path = f"/vigilancia/agent/reports/{request_id}/"
    status = await citizen.get(status_path, headers=_h())
    assert status.status_code == 200
    assert "targets" not in status.json()
    other = await citizen.get(status_path, headers=_h("wa:982655425"))
    assert other.status_code == 404
    response = await citizen.post(
        f"/vigilancia/edge/evidence-requests/{target}/respond/",
        headers=edge,
        json={"outcome": "no_match", "final": True, "detail": {"scanned": 8}},
    )
    assert response.status_code == 200
    status = await citizen.get(status_path, headers=_h())
    assert status.json()["status"] == "no_match"


async def test_whatsapp_retro_fails_closed_without_key_or_unique_link(client, db):
    body = _retro_body()
    assert (await client.post(RETRO_PATH, json=body)).status_code == 401
    assert (await client.post(RETRO_PATH, headers=_h(), json=body)).status_code == 403
    await _linked_reporter(db, key=None)
    assert (await client.post(RETRO_PATH, headers=_h(), json=body)).status_code == 409
    await _linked_reporter(db, sub="duplicate")
    assert (await client.post(RETRO_PATH, headers=_h(), json=body)).status_code == 403
    assert await db.scalar(select(EvidenceRequest.id)) is None


async def test_whatsapp_retro_checks_incident_owner_and_shared_quota(citizen, db):
    await _linked_reporter(db)
    incident = await _incident(db, await _site(db, owner="other-owner"))
    body = _retro_body()
    denied = await citizen.post(
        RETRO_PATH, headers=_h(), json={**body, "incident_id": incident.id}
    )
    assert denied.status_code == 404
    for _ in range(3):
        response = await citizen.post(RETRO_PATH, headers=_h(), json=body)
        assert response.status_code == 201
    web = await citizen.post(
        "/vigilancia/evidence-requests/",
        json={
            **LIMA,
            "class_hint": body["class_hint"],
            "ts_from": body["ts_from"],
            "ts_to": body["ts_to"],
        },
    )
    assert web.status_code == 429


async def test_agent_evidence_request_rate_limit(client, db, monkeypatch):
    from app.core import ratelimit

    calls = {"n": 0}

    async def always_false(*a, **k):
        calls["n"] += 1
        return False

    monkeypatch.setattr(ratelimit, "allowed", always_false)
    # agent_api importa `allowed` directo — patch en su módulo
    monkeypatch.setattr("app.domains.vigilancia.agent_api.allowed", always_false)
    r = await client.post(
        "/vigilancia/agent/evidence-requests/",
        json={"lat": LIMA["latitude"], "lon": LIMA["longitude"]},
        headers=_h(),
    )
    assert r.status_code == 429


# ── complaints draft ─────────────────────────────────────────────


async def test_complaint_draft_sin_incidente(client, db):
    r = await client.post(
        "/vigilancia/agent/complaints/draft/",
        json={"summary": "Me robaron la mochila en el mercado"},
        headers=_h(),
    )
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "draft"
    assert "borrador" in body["draft"].lower()


async def test_complaint_draft_incidente_opted_in(client, db):
    site = await _site(db, owner="vecino", opt_in=True)
    inc = await _incident(db, site)
    r = await client.post(
        "/vigilancia/agent/complaints/draft/",
        json={
            "summary": "Vi a una persona sospechosa",
            "incident_id": inc.id,
        },
        headers=_h("anonymous"),
    )
    assert r.status_code == 201
    assert r.json()["incident_id"] == inc.id


async def test_complaint_draft_incidente_ajeno_404(client, db):
    site = await _site(db, owner="otro", opt_in=False)
    inc = await _incident(db, site)
    r = await client.post(
        "/vigilancia/agent/complaints/draft/",
        json={"summary": "x" * 20, "incident_id": inc.id},
        headers=_h("anonymous"),
    )
    assert r.status_code == 404


# ── session router en comms inbound ──────────────────────────────


def _wa_msg(event_id, text):
    return {
        "event_id": event_id,
        "channel": "whatsapp",
        "provider": "meta_cloud",
        "profile_key": "amasuia_whatsapp",
        "sender": {"phone": "+51982655425", "name": "Juan"},
        "content": {"type": "text", "text": text},
    }


async def test_inbound_texto_intencion_abre_policia(client, db, monkeypatch):
    """Texto con intención de reporte + agent_runtime configurado →
    turno al agente; el inbound queda status=policia y NO crea
    incidente por el flujo pasivo."""
    monkeypatch.setattr(settings, "comms_inbound_token", "svc-tok")
    monkeypatch.setattr(settings, "agent_runtime_mode", "chat")
    monkeypatch.setattr(settings, "agent_runtime_url", "http://runtime:8090")
    monkeypatch.setattr(settings, "agent_service_token", "")

    from app.domains.vigilancia import comms_api

    async def fake_chat(message, session_id, phone_digits, agent_id="amasuia.policia"):
        if agent_id == "amasuia.router":
            return '{"target": "amasuia.policia"}'
        return "Soy PolicIA — cuéntame qué pasó."

    monkeypatch.setattr(comms_api, "_agent_chat", fake_chat)
    sent = {}

    class FakeComms:
        async def send_whatsapp(self, phone, text):
            sent["reply"] = text
            return {}

    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api.get_comms_client", lambda: FakeComms()
    )

    r = await client.post(
        "/vigilancia/comms/inbound/",
        json=_wa_msg("m_pol1", "me robaron el celular en el mercado"),
        headers={"X-Service-Token": "svc-tok"},
    )
    assert r.status_code == 202
    assert r.json()["status"] == "policia"
    assert "PolicIA" in sent["reply"]
    row = (await db.execute(select(ExternalInbound))).scalar_one()
    assert row.status == "policia"
    assert row.detail["agent"] == "amasuia.policia"
    # Sin incidente del flujo pasivo
    assert (await db.execute(select(Incident))).scalars().all() == []


async def test_inbound_sesion_activa_sin_intencion(client, db, monkeypatch):
    """Segundo mensaje neutro con sesión Redis viva → sigue yendo al
    agente aunque no matchee keywords."""
    monkeypatch.setattr(settings, "comms_inbound_token", "svc-tok")
    monkeypatch.setattr(settings, "agent_runtime_mode", "chat")
    monkeypatch.setattr(settings, "agent_runtime_url", "http://runtime:8090")

    from app.core.cache import get_redis
    from app.domains.vigilancia import comms_api

    await get_redis().set(
        "amasuia:policia:sess:51982655425", "wa-51982655425-abc", ex=1800
    )

    async def fake_chat(message, session_id, phone_digits, agent_id="amasuia.policia"):
        assert session_id == "wa-51982655425-abc"
        if agent_id == "amasuia.router":
            return '{"target": "amasuia.policia"}'
        return "¿En qué dirección fue?"

    monkeypatch.setattr(comms_api, "_agent_chat", fake_chat)

    class FakeComms:
        async def send_whatsapp(self, phone, text):
            return {}

    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api.get_comms_client", lambda: FakeComms()
    )
    r = await client.post(
        "/vigilancia/comms/inbound/",
        json=_wa_msg("m_pol2", "fue cerca del parque"),
        headers={"X-Service-Token": "svc-tok"},
    )
    assert r.json()["status"] == "policia"


async def test_inbound_runtime_caido_failsoft(client, db, monkeypatch):
    """agent-runtime caído → _agent_chat devuelve None → el inbound
    sigue el flujo pasivo (rejected por remitente sin sitio)."""
    monkeypatch.setattr(settings, "comms_inbound_token", "svc-tok")
    monkeypatch.setattr(settings, "agent_runtime_mode", "chat")
    monkeypatch.setattr(settings, "agent_runtime_url", "http://runtime:8090")

    from app.domains.vigilancia import comms_api

    async def fake_chat(*a, **k):
        return None

    monkeypatch.setattr(comms_api, "_agent_chat", fake_chat)
    r = await client.post(
        "/vigilancia/comms/inbound/",
        json=_wa_msg("m_pol3", "me robaron el celular"),
        headers={"X-Service-Token": "svc-tok"},
    )
    assert r.status_code == 202
    row = (await db.execute(select(ExternalInbound))).scalar_one()
    assert row.status == "rejected"  # flujo pasivo: sin sitio


# ── edges (T93 — agente técnico) ─────────────────────────────────


async def _edge(db, site, status="online"):
    from app.domains.vigilancia.models import Agent

    ag = Agent(
        site_id=site.id,
        kind="box",
        device_key_hash=f"dk-{site.id}-{status}",
        status=status,
        firmware_ver="1.2.3",
        last_seen_at=datetime.now(UTC),
    )
    db.add(ag)
    await db.flush()
    return ag


async def test_edges_anonimo_vacio(client, db):
    r = await client.get("/vigilancia/agent/edges/", headers=_h("anonymous"))
    assert r.status_code == 200
    assert r.json()["items"] == []
    assert r.json()["verified"] is False


async def test_edges_owner_ve_agentes_y_camaras(client, db):
    from app.domains.vigilancia.models import Camera

    db.add(UserProfile(sub="citizen-test-1", phone="+51 982 655 425"))
    site = await _site(db, owner="citizen-test-1")
    ag = await _edge(db, site)
    db.add(
        Camera(
            site_id=site.id,
            agent_id=ag.id,
            name="Sala",
            brand="ezviz",
            status="active",
        )
    )
    await db.commit()

    r = await client.get("/vigilancia/agent/edges/", headers=_h())
    assert r.status_code == 200
    body = r.json()
    assert body["verified"] is True
    item = body["items"][0]
    assert item["site_name"] == "Casa"
    assert item["agents"][0]["agent_id"] == ag.id
    assert item["agents"][0]["firmware_ver"] == "1.2.3"
    assert item["cameras"][0]["name"] == "Sala"
    # issues del watchdog viajan con remediation — sin PII ni evidencia
    for issue in item["agents"][0]["issues"]:
        assert "remediation" in issue or "kind" in issue


async def test_edges_otro_usuario_no_ve(client, db):
    site = await _site(db, owner="otro")
    await _edge(db, site)
    await db.commit()
    r = await client.get("/vigilancia/agent/edges/", headers=_h())
    assert r.json()["items"] == []


async def test_escalate_crea_ticket(client, db):
    from app.domains.vigilancia.models import ContactRequest

    r = await client.post(
        "/vigilancia/agent/escalate/",
        headers=_h(),
        json={
            "reason": "edge offline >24h",
            "summary": "El edge del sitio lleva 2 dias sin heartbeat.",
        },
    )
    assert r.status_code == 201
    ticket_id = r.json()["ticket_id"]
    ticket = await db.get(ContactRequest, ticket_id)
    assert ticket.organizacion == "soporte:agente-ia"
    assert "edge offline" in ticket.mensaje
    assert ticket.telefono == "51982655425"


async def test_escalate_perfil_resuelve_contacto(client, db):
    from app.domains.vigilancia.models import ContactRequest

    db.add(
        UserProfile(
            sub="citizen-esc-1",
            phone="+51 982 655 425",
            email="vecino@test.pe",
            display_name="Vecino Test",
        )
    )
    await db.commit()
    r = await client.post(
        "/vigilancia/agent/escalate/",
        headers=_h("wa:51982655425"),
        json={"reason": "duda", "summary": "Usuario pide humano."},
    )
    assert r.status_code == 201
    ticket = await db.get(ContactRequest, r.json()["ticket_id"])
    assert ticket.email == "vecino@test.pe"
    assert ticket.nombre == "Vecino Test"


async def test_escalate_sin_service_token_401(client, db):
    r = await client.post(
        "/vigilancia/agent/escalate/",
        json={"reason": "abc", "summary": "def"},
    )
    assert r.status_code in (401, 403)
