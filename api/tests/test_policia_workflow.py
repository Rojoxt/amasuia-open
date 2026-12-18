"""T104/R34: PolicIA durable — workflow /workflows/run con pasos
predefinidos, HITL approve/reject vía WhatsApp y pins de ubicación."""

import json
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.config import settings
from app.core.cache import get_redis
from app.domains.vigilancia.models import EvidenceRequest

TOKEN = "svc-token-test"
PHONE = "+51982655425"
DIGITS = "51982655425"
WF_KEY = f"amasuia:policia:wf:{DIGITS}"


def _msg(
    event_id,
    phone=PHONE,
    ctype="text",
    text="me robaron la bici",
    location=None,
):
    content = {"type": ctype, "text": text}
    if location:
        content["location"] = location
    return {
        "event_id": event_id,
        "channel": "whatsapp",
        "provider": "meta_cloud",
        "profile_key": "amasuia_whatsapp",
        "sender": {"phone": phone, "name": "Juan"},
        "content": content,
    }


@pytest.fixture(autouse=True)
def _runtime(monkeypatch):
    monkeypatch.setattr(settings, "comms_inbound_token", TOKEN)
    monkeypatch.setattr(settings, "agent_runtime_url", "http://runtime:8090")
    monkeypatch.setattr(settings, "agent_runtime_mode", "auto")


@pytest.fixture(autouse=True)
async def _clean_wf():
    await get_redis().delete(WF_KEY)
    yield
    await get_redis().delete(WF_KEY)


class FakeComms:
    def __init__(self):
        self.sent = []

    async def send_whatsapp(self, phone, text):
        self.sent.append((phone, text))
        return {}


def _paused_detail(tool="amasuia_draft_complaint"):
    return {
        "run": {"run_id": "run-1", "status": "paused_waiting_approval"},
        "steps": [
            {
                "step_id": "step-9",
                "status": "paused_waiting_approval",
                "tool_name": tool,
                "outputs": {},
            }
        ],
    }


def _completed_detail():
    return {
        "run": {"run_id": "run-1", "status": "completed"},
        "steps": [
            {
                "tool_name": "amasuia_create_evidence_request",
                "status": "completed",
                "outputs": {"id": 7},
            },
            {
                "tool_name": "amasuia_draft_complaint",
                "status": "completed",
                "outputs": {"chain_hash": "folio-abc"},
            },
        ],
    }


async def _seed_pending(**over):
    state = {
        "sid": "wa-test",
        "pending": {
            "run_id": "run-1",
            "step_id": "step-9",
            "tool": "amasuia_draft_complaint",
        },
        "narrative": "me robaron la bici",
    }
    state.update(over)
    await get_redis().set(WF_KEY, json.dumps(state))


def _router_fake(calls, target=None, reply="ok"):
    """Mock de `_agent_chat` post-router: la llamada al router-agente
    devuelve la directiva JSON (como amasuia.router real) y las demás
    devuelven el texto del especialista."""

    async def fake_chat(message, session_id, phone_digits, agent_id="amasuia.policia"):
        calls.append((agent_id, session_id))
        if agent_id == "amasuia.router":
            return json.dumps({"target": target}) if target else None
        return reply

    return fake_chat


async def test_workflow_intent_pausa_y_pide_confirmacion(client, db, monkeypatch):
    chat_calls = []
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api._agent_chat",
        _router_fake(chat_calls, "amasuia.policia"),
    )
    calls = []

    async def fake_wf(method, path, phone_digits, session_id, payload=None):
        calls.append((method, path, payload))
        return _paused_detail()

    monkeypatch.setattr("app.domains.vigilancia.comms_api._wf_api", fake_wf)
    comms = FakeComms()
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api.get_comms_client", lambda: comms
    )

    r = await client.post(
        "/vigilancia/comms/inbound/",
        json=_msg("wf1", text="Quiero una denuncia porque me robaron la bici"),
        headers={"X-Service-Token": TOKEN},
    )
    assert r.status_code == 202
    assert r.json()["status"] == "policia"
    assert calls[0][0] == "POST" and calls[0][1] == "/api/v1/workflows/run"
    payload = calls[0][2]
    assert payload["agent_id"] == "amasuia.policia-report"
    tools = [s["tool_name"] for s in payload["steps"]]
    assert "amasuia_draft_complaint" in tools
    assert "amasuia_create_evidence_request" not in tools  # sin pin aún
    assert "SI" in comms.sent[0][1]

    state = json.loads(await get_redis().get(WF_KEY))
    assert state["pending"]["run_id"] == "run-1"
    assert "robaron" in state["narrative"]


async def test_workflow_confirm_responde_con_folios(client, db, monkeypatch):
    await _seed_pending()
    calls = []

    async def fake_wf(method, path, phone_digits, session_id, payload=None):
        calls.append((method, path, payload))
        return _completed_detail()

    monkeypatch.setattr("app.domains.vigilancia.comms_api._wf_api", fake_wf)
    comms = FakeComms()
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api.get_comms_client", lambda: comms
    )

    r = await client.post(
        "/vigilancia/comms/inbound/",
        json=_msg("wf2", text="SI"),
        headers={"X-Service-Token": TOKEN},
    )
    assert r.status_code == 202
    assert "/steps/step-9/approve" in calls[0][1]
    assert calls[0][2] == {"decision": "approved"}
    reply = comms.sent[0][1]
    assert "folio-abc" in reply and "ID 7" in reply
    state = json.loads(await get_redis().get(WF_KEY))
    assert state["pending"] is None


async def test_whatsapp_retro_pin_window_and_confirmation(client, db, monkeypatch):
    calls = []
    tool = "amasuia_create_retro_evidence_request"

    async def fake_wf(method, path, phone_digits, session_id, payload=None):
        assert phone_digits == DIGITS
        calls.append((path, payload))
        if path.endswith("/approve"):
            return {
                "run": {"status": "completed"},
                "steps": [
                    {
                        "tool_name": tool,
                        "status": "completed",
                        "outputs": {"id": 47, "status": "pending"},
                    }
                ],
            }
        return _paused_detail(tool)

    comms = FakeComms()
    monkeypatch.setattr("app.domains.vigilancia.comms_api._wf_api", fake_wf)
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api.get_comms_client", lambda: comms
    )
    local = datetime.now(UTC) - timedelta(hours=5)
    start = local - timedelta(hours=2)
    end = local - timedelta(hours=1)
    command = f"BUSCAR {start:%Y-%m-%d %H:%M} {end:%Y-%m-%d %H:%M} vehículo"
    messages = [
        _msg("retro-1", text=command),
        _msg(
            "retro-2",
            ctype="location",
            text="",
            location={
                "latitude": -12.16,
                "longitude": -76.96,
            },
        ),
        _msg("retro-3", text=command),
        _msg("retro-4", text="sí, pero no todavía"),
        _msg("retro-5", text="SÍ"),
    ]
    for message in messages:
        response = await client.post(
            "/vigilancia/comms/inbound/",
            json=message,
            headers={"X-Service-Token": TOKEN},
        )
        assert response.status_code == 202

    assert len(calls) == 2
    step = calls[0][1]["steps"][0]
    assert step["tool_name"] == tool
    assert step["inputs"] == {
        "lat": -12.16,
        "lon": -76.96,
        "class_hint": "car",
        "ts_from": f"{start:%Y-%m-%dT%H:%M}:00-05:00",
        "ts_to": f"{end:%Y-%m-%dT%H:%M}:00-05:00",
    }
    assert calls[1][1] == {"decision": "approved"}
    assert "47" in comms.sent[-1][1]
    assert "pendiente" in comms.sent[-1][1]
    assert "autoridad" not in comms.sent[-1][1]


async def test_workflow_reject_cancela(client, db, monkeypatch):
    await _seed_pending()
    calls = []

    async def fake_wf(method, path, phone_digits, session_id, payload=None):
        calls.append((method, path, payload))
        return {
            "run": {"run_id": "run-1", "status": "cancelled"},
            "steps": [],
        }

    monkeypatch.setattr("app.domains.vigilancia.comms_api._wf_api", fake_wf)
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api.get_comms_client", lambda: FakeComms()
    )

    await client.post(
        "/vigilancia/comms/inbound/",
        json=_msg("wf3", text="NO gracias"),
        headers={"X-Service-Token": TOKEN},
    )
    assert calls[0][2] == {"decision": "rejected"}


async def test_workflow_runtime_caido_failsoft(client, db, monkeypatch):
    """agent-runtime caído → flujo pasivo (nunca se pierde el mensaje)."""

    async def fake_wf(*a, **k):
        return None

    monkeypatch.setattr("app.domains.vigilancia.comms_api._wf_api", fake_wf)
    comms = FakeComms()
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api.get_comms_client", lambda: comms
    )

    r = await client.post(
        "/vigilancia/comms/inbound/",
        json=_msg("wf4", text="Quiero una denuncia por el robo de mi bici"),
        headers={"X-Service-Token": TOKEN},
    )
    assert r.status_code == 202
    # Sin sitio → flujo pasivo rejected, no excepción
    assert r.json()["status"] == "rejected"


async def test_pin_en_sesion_workflow_no_crea_evidence_request_pasivo(
    client, db, monkeypatch
):
    """Pin con sesión PolicIA activa → se guarda para el workflow; el
    flujo pasivo R41 NO debe duplicar la evidence_request."""
    await _seed_pending()
    # limpiar pending para simular sesión sin aprobación abierta
    state = json.loads(await get_redis().get(WF_KEY))
    state["pending"] = None
    await get_redis().set(WF_KEY, json.dumps(state))
    comms = FakeComms()
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api.get_comms_client", lambda: comms
    )

    r = await client.post(
        "/vigilancia/comms/inbound/",
        json=_msg(
            "wf5",
            ctype="location",
            text=None,
            location={"latitude": -15.83, "longitude": -70.24},
        ),
        headers={"X-Service-Token": TOKEN},
    )
    assert r.status_code == 202
    assert r.json()["status"] == "policia"
    assert "ubicación recibida" in comms.sent[0][1].lower()
    state = json.loads(await get_redis().get(WF_KEY))
    assert state["loc"]["lat"] == -15.83
    # No se creó evidence_request por el camino pasivo
    assert (await db.execute(select(EvidenceRequest))).scalars().all() == []


async def test_pin_con_intencion_inicia_sesion(client, db, monkeypatch):
    """Pin + caption con intención de reporte → abre sesión y guarda el
    punto aunque no hubiera sesión previa."""
    comms = FakeComms()
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api.get_comms_client", lambda: comms
    )
    r = await client.post(
        "/vigilancia/comms/inbound/",
        json=_msg(
            "wf6",
            ctype="location",
            text="necesito ayuda aquí",
            location={"latitude": -15.83, "longitude": -70.24},
        ),
        headers={"X-Service-Token": TOKEN},
    )
    assert r.status_code == 202
    assert r.json()["status"] == "policia"
    state = json.loads(await get_redis().get(WF_KEY))
    assert state["loc"]["lon"] == -70.24
    assert state["sid"].startswith("wa-")


async def test_pin_con_sitio_sigue_flujo_pasivo(client, db, monkeypatch):
    """Regresión CI: remitente registrado + pin con caption de intención
    → el flujo pasivo crea incidente+evidence_request (attached), NO lo
    intercepta el workflow PolicIA."""
    from geoalchemy2 import WKTElement

    from app.domains.vigilancia.models import Camera, Incident, Site

    site = Site(
        owner_user_id="citizen-test-1",
        name="Casa",
        type="home",
        contact_phone=PHONE,
        geom=WKTElement("POINT(-77.0428 -12.0464)", srid=4326),
    )
    db.add(site)
    await db.flush()
    db.add(Camera(site_id=site.id, name="Sala", brand="ezviz", assist_reports=True))
    await db.commit()

    class FakeComms:
        async def send_whatsapp(self, phone, text):
            return {}

    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api.get_comms_client", lambda: FakeComms()
    )
    r = await client.post(
        "/vigilancia/comms/inbound/",
        json=_msg(
            "wf7",
            ctype="location",
            text="solicito evidencia inmediata",
            location={"latitude": -12.0464, "longitude": -77.0428},
        ),
        headers={"X-Service-Token": TOKEN},
    )
    assert r.status_code == 202
    assert r.json()["status"] == "attached"
    assert (await db.execute(select(Incident))).scalar_one() is not None
    # No se abrió sesión PolicIA para este remitente
    assert await get_redis().get(WF_KEY) is None


# ── T93: agente técnico (amasuia.tecnico) ────────────────────────

TEC_KEY = f"amasuia:tecnico:sess:{DIGITS}"
SESS_KEY = f"amasuia:agent:sess:{DIGITS}"


@pytest.fixture(autouse=True)
async def _clean_tec():
    await get_redis().delete(TEC_KEY, SESS_KEY)
    yield
    await get_redis().delete(TEC_KEY, SESS_KEY)


async def test_tecnico_intent_rutea_a_agente_tecnico(client, db, monkeypatch):
    """Router → amasuia.tecnico: el turno sigue con el especialista en
    el mismo session_id, no abre el workflow de denuncia."""
    calls = []
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api._agent_chat",
        _router_fake(calls, "amasuia.tecnico", "Revisa el edge."),
    )
    comms = FakeComms()
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api.get_comms_client", lambda: comms
    )

    r = await client.post(
        "/vigilancia/comms/inbound/",
        json=_msg("tec1", text="mi camara no funciona, sale sin imagen"),
        headers={"X-Service-Token": TOKEN},
    )
    assert r.status_code == 202
    assert r.json()["status"] == "tecnico"
    assert [a for a, _ in calls] == ["amasuia.router", "amasuia.tecnico"]
    # T94: la sesión vive en la key unificada con agent=tecnico
    sess = json.loads(await get_redis().get(SESS_KEY))
    assert sess["agent"] == "amasuia.tecnico"
    assert sess["sid"].startswith("wa-")


async def test_tecnico_sesion_neutra_continua(client, db, monkeypatch):
    """Sesión técnica viva + texto neutro: el router (que ve la misma
    sesión) decide técnico y el especialista reusa el sid heredado."""
    await get_redis().set(TEC_KEY, "wa-tec-test")
    calls = []
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api._agent_chat",
        _router_fake(calls, "amasuia.tecnico", "Sigo aquí — ¿la cámara volvió?"),
    )
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api.get_comms_client", lambda: FakeComms()
    )

    r = await client.post(
        "/vigilancia/comms/inbound/",
        json=_msg("tec2", text="y ahora?"),
        headers={"X-Service-Token": TOKEN},
    )
    assert r.json()["status"] == "tecnico"
    assert calls == [
        ("amasuia.router", "wa-tec-test"),
        ("amasuia.tecnico", "wa-tec-test"),
    ]


async def test_reporte_fuerte_gana_sobre_tecnico(client, db, monkeypatch):
    """Router → amasuia.policia en texto que mezcla soporte y reporte:
    el especialista es PolicIA (chat en mode chat)."""
    calls = []
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api._agent_chat",
        _router_fake(calls, "amasuia.policia", "Entendido, te ayudo."),
    )
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api.get_comms_client", lambda: FakeComms()
    )
    # mode chat para aislar del workflow durable
    monkeypatch.setattr(settings, "agent_runtime_mode", "chat")

    r = await client.post(
        "/vigilancia/comms/inbound/",
        json=_msg("tec3", text="me robaron la camara del vecino"),
        headers={"X-Service-Token": TOKEN},
    )
    assert r.json()["status"] == "policia"
    assert [a for a, _ in calls] == ["amasuia.router", "amasuia.policia"]


async def test_pendiente_hitl_policia_cede_tecnico(client, db, monkeypatch):
    """Aprobación HITL pendiente de PolicIA → 'SI' resuelve el workflow
    sin pasar por el router (no se re-rutea una decisión humana)."""
    await _seed_pending()
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api.get_comms_client", lambda: FakeComms()
    )
    calls = []
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api._agent_chat",
        _router_fake(calls, "amasuia.tecnico"),
    )

    async def fake_wf(method, path, phone_digits, session_id, payload=None):
        return _completed_detail()

    monkeypatch.setattr("app.domains.vigilancia.comms_api._wf_api", fake_wf)
    # sesión técnica sembrada — el 'SI' igual debe ir a PolicIA
    await get_redis().set(TEC_KEY, "wa-tec-x")

    r = await client.post(
        "/vigilancia/comms/inbound/",
        json=_msg("tec4", text="si"),
        headers={"X-Service-Token": TOKEN},
    )
    assert r.json()["status"] == "policia"
    assert calls == []  # HITL pendiente: ni router ni especialista


# ── T94: orquestador — sesión unificada entre agentes ────────────


async def test_tecnico_no_roba_sesion_policia_neutra(client, db, monkeypatch):
    """Sesión unificada con agent=policia + texto neutro + router caído
    (sin respuesta) → el fallback conserva PolicIA; un especialista no
    roba la sesión ajena."""
    await get_redis().set(
        SESS_KEY, json.dumps({"sid": "wa-policia-1", "agent": "amasuia.policia"})
    )
    calls = []

    async def fake_chat(message, session_id, phone_digits, agent_id="amasuia.policia"):
        calls.append(agent_id)
        # Router sin respuesta → fallback al agente de la sesión.
        return None if agent_id == "amasuia.router" else "Sigo con tu reporte."

    monkeypatch.setattr("app.domains.vigilancia.comms_api._agent_chat", fake_chat)
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api.get_comms_client", lambda: FakeComms()
    )
    # mode chat para aislar del workflow durable
    monkeypatch.setattr(settings, "agent_runtime_mode", "chat")
    r = await client.post(
        "/vigilancia/comms/inbound/",
        json=_msg("orc1", text="y que sigue?"),
        headers={"X-Service-Token": TOKEN},
    )
    assert r.json()["status"] == "policia"
    assert calls == ["amasuia.router", "amasuia.policia"]


async def test_cambio_de_agente_comparte_session_id(client, db, monkeypatch):
    """Sesión PolicIA + router decide técnico: MISMO session_id → la
    memoria del runtime arrastra el contexto del caso entre agentes."""
    await get_redis().set(
        SESS_KEY, json.dumps({"sid": "wa-compartido", "agent": "amasuia.policia"})
    )
    calls = []
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api._agent_chat",
        _router_fake(calls, "amasuia.tecnico", "ok"),
    )
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api.get_comms_client", lambda: FakeComms()
    )
    r = await client.post(
        "/vigilancia/comms/inbound/",
        json=_msg("orc2", text="mi camara esta offline"),
        headers={"X-Service-Token": TOKEN},
    )
    assert r.json()["status"] == "tecnico"
    assert calls == [
        ("amasuia.router", "wa-compartido"),
        ("amasuia.tecnico", "wa-compartido"),
    ]
    # y el agent registrado pasa a tecnico para el próximo turno neutro
    sess = json.loads(await get_redis().get(SESS_KEY))
    assert sess["agent"] == "amasuia.tecnico"
    assert sess["sid"] == "wa-compartido"


async def test_sesion_legacy_migra(client, db, monkeypatch):
    """Una sesión vieja de `amasuia:policia:sess:` sigue funcionando —
    el fallback la lee y la próxima escritura la migra a la key nueva."""
    await get_redis().set(f"amasuia:policia:sess:{DIGITS}", "wa-legacy-1")
    calls = []
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api._agent_chat",
        _router_fake(calls, "amasuia.policia", "ok"),
    )
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api.get_comms_client", lambda: FakeComms()
    )
    monkeypatch.setattr(settings, "agent_runtime_mode", "chat")
    r = await client.post(
        "/vigilancia/comms/inbound/",
        json=_msg("orc3", text="necesito ayuda con mi denuncia"),
        headers={"X-Service-Token": TOKEN},
    )
    assert r.json()["status"] == "policia"
    assert calls[-1] == ("amasuia.policia", "wa-legacy-1")


# ── T41: asistente de instalación (amasuia.install) ──────────────

INST_KEY = SESS_KEY  # sesión unificada — mismo namespace


async def test_install_intent_rutea_a_agente_instalador(client, db, monkeypatch):
    """Router → amasuia.install para alta/configuración inicial."""
    calls = []
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api._agent_chat",
        _router_fake(calls, "amasuia.install", "Paso 1: abre la app…"),
    )
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api.get_comms_client", lambda: FakeComms()
    )
    r = await client.post(
        "/vigilancia/comms/inbound/",
        json=_msg("inst1", text="quiero instalar mi camara nueva"),
        headers={"X-Service-Token": TOKEN},
    )
    assert r.json()["status"] == "install"
    assert [a for a, _ in calls] == ["amasuia.router", "amasuia.install"]
    sess = json.loads(await get_redis().get(INST_KEY))
    assert sess["agent"] == "amasuia.install"


async def test_install_sesion_neutra_continua(client, db, monkeypatch):
    """Sesión de instalación + respuesta neutra del wizard → el router
    decide install y el especialista reusa el sid."""
    await get_redis().set(
        SESS_KEY,
        json.dumps({"sid": "wa-inst-x", "agent": "amasuia.install"}),
    )
    calls = []
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api._agent_chat",
        _router_fake(calls, "amasuia.install", "Siguiente: escanea el QR."),
    )
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api.get_comms_client", lambda: FakeComms()
    )
    r = await client.post(
        "/vigilancia/comms/inbound/",
        json=_msg("inst2", text="listo, escanee el qr"),
        headers={"X-Service-Token": TOKEN},
    )
    assert r.json()["status"] == "install"
    assert calls == [
        ("amasuia.router", "wa-inst-x"),
        ("amasuia.install", "wa-inst-x"),
    ]


async def test_install_pivotea_a_tecnico_por_soporte(client, db, monkeypatch):
    """Sesión de instalación + texto de soporte → el router pivota a
    técnico con el MISMO session_id."""
    await get_redis().set(
        SESS_KEY, json.dumps({"sid": "wa-inst-y", "agent": "amasuia.install"})
    )
    calls = []
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api._agent_chat",
        _router_fake(calls, "amasuia.tecnico", "ok"),
    )
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api.get_comms_client", lambda: FakeComms()
    )
    r = await client.post(
        "/vigilancia/comms/inbound/",
        json=_msg("inst3", text="mi camara salio offline despues de instalar"),
        headers={"X-Service-Token": TOKEN},
    )
    assert r.json()["status"] == "tecnico"
    assert calls == [
        ("amasuia.router", "wa-inst-y"),
        ("amasuia.tecnico", "wa-inst-y"),
    ]


async def test_install_reporte_fuerte_gana(client, db, monkeypatch):
    """Texto de instalación que en realidad es reporte → el router
    decide PolicIA, no install."""
    calls = []
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api._agent_chat",
        _router_fake(calls, "amasuia.policia", "Entendido."),
    )
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api.get_comms_client", lambda: FakeComms()
    )
    monkeypatch.setattr(settings, "agent_runtime_mode", "chat")
    r = await client.post(
        "/vigilancia/comms/inbound/",
        json=_msg("inst4", text="me robaron la camara nueva"),
        headers={"X-Service-Token": TOKEN},
    )
    assert r.json()["status"] == "policia"
    assert [a for a, _ in calls] == ["amasuia.router", "amasuia.policia"]


async def test_router_direct_responde_sin_especialista(client, db, monkeypatch):
    """Directiva {"target":"direct","reply":...} del router → respuesta
    inmediata sin llamar a un especialista (saludo, fuera de alcance)."""
    calls = []

    async def fake_chat(message, session_id, phone_digits, agent_id="amasuia.policia"):
        calls.append(agent_id)
        return json.dumps({"target": "direct", "reply": "Hola, ¿en qué te ayudo?"})

    monkeypatch.setattr("app.domains.vigilancia.comms_api._agent_chat", fake_chat)
    comms = FakeComms()
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api.get_comms_client", lambda: comms
    )
    r = await client.post(
        "/vigilancia/comms/inbound/",
        json=_msg("dir1", text="hola"),
        headers={"X-Service-Token": TOKEN},
    )
    assert r.json()["status"] == "router"
    assert calls == ["amasuia.router"]
    assert comms.sent[0][1] == "Hola, ¿en qué te ayudo?"


async def test_router_caido_sin_sesion_cae_a_pasivo(client, db, monkeypatch):
    """Router sin respuesta y sin sesión → no hay a quién enrutar →
    flujo pasivo normal (remitente sin sitio → rejected)."""
    calls = []
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api._agent_chat",
        _router_fake(calls, None),  # router → None
    )
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api.get_comms_client", lambda: FakeComms()
    )
    r = await client.post(
        "/vigilancia/comms/inbound/",
        json=_msg("down1", text="hola buenas tardes"),
        headers={"X-Service-Token": TOKEN},
    )
    assert r.json()["status"] == "rejected"
    assert [a for a, _ in calls] == ["amasuia.router"]


async def test_approved_draft_without_folio_followup(client, monkeypatch):
    await _seed_pending()

    async def complete(*args):
        return {
            "run": {"status": "completed"},
            "steps": [
                {
                    "tool_name": "amasuia_draft_complaint",
                    "status": "completed",
                    "outputs": {
                        "status": "draft",
                        "folio": None,
                        "draft": "texto privado",
                    },
                }
            ],
        }

    comms = FakeComms()
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api.get_comms_client", lambda: comms
    )
    monkeypatch.setattr("app.domains.vigilancia.comms_api._wf_api", complete)
    for i, text in enumerate(
        ["SI", "Mándame el reporte en PDF", "El que acabaste de crear"]
    ):
        resp = await client.post(
            "/vigilancia/comms/inbound/",
            json=_msg(f"reply-{i}", text=text),
            headers={"X-Service-Token": TOKEN},
        )
        assert resp.status_code == 202
        reply = comms.sent[-1][1]
        assert "borrador" in reply.lower() and "sin folio" in reply.lower()
        assert "texto privado" not in reply and "Reporte procesado" not in reply
    assert "PDF" in comms.sent[1][1]


async def test_router_then_native_pin_keeps_context(client, db, monkeypatch):
    from app.domains.vigilancia.models import Incident

    async def direct(*args, **kwargs):
        return '{"target":"direct","reply":"¿Qué pasó?"}'

    comms = FakeComms()
    monkeypatch.setattr("app.domains.vigilancia.comms_api._agent_chat", direct)
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api.get_comms_client", lambda: comms
    )
    messages = [
        _msg("hello", text="Hola necesito ayuda"),
        _msg(
            "where",
            ctype="location",
            text="",
            location={"latitude": -12.1, "longitude": -77.01},
        ),
        _msg("details", text="Estoy aqui, necesito ayuda"),
        _msg("follow", text="Mandame el reporte en PDF"),
    ]
    responses = [
        (
            await client.post(
                "/vigilancia/comms/inbound/",
                json=message,
                headers={"X-Service-Token": TOKEN},
            )
        ).json()
        for message in messages
    ]
    assert responses[0]["status"] == "router"
    folio = responses[1]["folio"]
    assert all(r["folio"] == folio for r in responses[1:])
    assert "PDF" in comms.sent[-1][1] and folio in comms.sent[-1][1]
    assert not await db.scalar(select(Incident))
    assert not await db.scalar(select(EvidenceRequest))


async def test_receipt_is_private_and_does_not_extend_its_expiry(
    client, db, monkeypatch
):
    from app.domains.vigilancia.models import ExternalInbound

    comms = FakeComms()
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api.get_comms_client", lambda: comms
    )
    row = ExternalInbound(
        event_id="prior",
        channel="whatsapp",
        provider="meta_cloud",
        profile_key="amasuia_whatsapp",
        sender_phone=PHONE,
        content_type="text",
        status="policia",
        detail={"receipt": "borrador sin folio"},
    )
    db.add(row)
    await db.commit()
    for i, phone in enumerate([PHONE, "+51999000123", PHONE]):
        if i == 2:
            row.created_at = datetime.now(UTC) - timedelta(minutes=31)
            await db.commit()
        await client.post(
            "/vigilancia/comms/inbound/",
            json=_msg(f"pdf{i}", phone=phone, text="Mi reporte en PDF"),
            headers={"X-Service-Token": TOKEN},
        )
        assert ("borrador sin folio" in comms.sent[-1][1]) == (i == 0)
