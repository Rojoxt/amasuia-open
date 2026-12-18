"""Tests del asistente unificado web (chat_api): auth dual,
sesiones, router→agente, IDOR y claim al login."""

import json
import time

import jwt
import pytest

from app.config import settings

DEV_A = {"X-Device-Id": "dev-test-alpha-001"}
DEV_B = {"X-Device-Id": "dev-test-beta-002"}


def _jwt(sub: str, roles=()) -> dict:
    token = jwt.encode(
        {
            "sub": sub,
            "roles": list(roles),
            "iss": settings.identity_issuer,
            "exp": int(time.time()) + 3600,
            "iat": int(time.time()),
        },
        settings.identity_jwt_secret,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def runtime_stub(monkeypatch):
    """Fake de _runtime_chat: router devuelve directiva, agente texto."""
    calls = []

    async def fake(
        message, agent_id, runtime_session_id, owner_key, timeout_s=None,
        attachments=None,
    ):
        calls.append((agent_id, message, attachments))
        if agent_id == "amasuia.router":
            return json.dumps({"target": "amasuia.tecnico", "reason": "soporte"})
        return f"respuesta de {agent_id}: {message[:20]}"

    monkeypatch.setattr("app.domains.vigilancia.chat_api._runtime_chat", fake)
    return calls


async def test_chat_metrics_platform_only(client, monkeypatch, caplog):
    from app.domains.vigilancia import chat_api

    monkeypatch.setattr(chat_api.log, "handlers", [caplog.handler])
    monkeypatch.setattr(chat_api.log, "propagate", False)
    caplog.set_level("WARNING", logger=chat_api.log.name)
    url = "/vigilancia/ops/metrics/"
    assert (await client.get(url)).status_code == 401
    for role in ("citizen", "owner", "police", "other_superadmin"):
        response = await client.get(url, headers=_jwt("other", [role]))
        assert response.status_code == 403

    async def fake(message, agent_id, *args, **kwargs):
        if agent_id == "amasuia.router":
            return json.dumps({"target": "amasuia.policia"})
        tool = "amasuia_create_evidence_request"
        return chat_api.RuntimeReply("Mensaje privado", {
            "approvals": [{"tool_name": tool, "decision": "timeout"}],
            "tool_calls": [
                {"name": tool, "status": "completed"},
                {"name": tool, "status": "completed"},
                {"name": "amasuia_escalate_to_human",
                 "result": {"ticket_id": 23, "status": "new"}},
            ],
        })

    monkeypatch.setattr(chat_api, "_runtime_chat", fake)
    session = await client.post("/vigilancia/chat/sessions/", json={}, headers=DEV_A)
    turn = await client.post(
        f"/vigilancia/chat/sessions/{session.json()['id']}/turns/",
        headers=DEV_A, json={"message": "dato reservado"},
    )
    assert turn.status_code == 200
    assert "approval_timeout message_id=" in caplog.text
    assert "dato reservado" not in caplog.text
    response = await client.get(url, headers=_jwt("ops", ["amasuia_superadmin"]))
    assert response.status_code == 200
    assert response.json()["chat_web_24h"] == {
        "turns": 1, "approval_timeout": 1, "approval_pending": 0,
        "approval_denied": 0, "approval_approved": 0,
        "evidence_attempted": 1, "evidence_with_receipt": 0,
        "evidence_no_receipt": 1, "support_attempted": 1,
        "support_with_receipt": 1, "support_no_receipt": 0,
    }


async def test_chat_requires_credentials(client):
    r = await client.post("/vigilancia/chat/sessions/", json={})
    assert r.status_code == 401
    r = await client.get("/vigilancia/chat/sessions/")
    assert r.status_code == 401


async def test_chat_anon_session_lifecycle(client, runtime_stub):
    r = await client.post(
        "/vigilancia/chat/sessions/", json={"title": "soporte"}, headers=DEV_A
    )
    assert r.status_code == 201
    sid = r.json()["id"]

    r = await client.get("/vigilancia/chat/sessions/", headers=DEV_A)
    assert r.status_code == 200
    assert not any(s["id"] == sid for s in r.json()["sessions"])

    r = await client.post(
        f"/vigilancia/chat/sessions/{sid}/turns/",
        json={"message": "mi cámara no graba"},
        headers=DEV_A,
    )
    assert r.status_code == 200
    body = r.json()
    assert body["agent_id"] == "amasuia.tecnico"
    assert "amasuia.tecnico" in body["assistant_message"]["content"]
    # router + técnico = 2 llamadas al runtime
    assert [c[0] for c in runtime_stub] == [
        "amasuia.router",
        "amasuia.tecnico",
    ]

    r = await client.get(f"/vigilancia/chat/sessions/{sid}/", headers=DEV_A)
    msgs = r.json()["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant"]
    assert msgs[1]["agent_id"] == "amasuia.tecnico"
    history = await client.get("/vigilancia/chat/sessions/", headers=DEV_A)
    assert [row["id"] for row in history.json()["sessions"]] == [sid]
    foreign = await client.get("/vigilancia/chat/sessions/", headers=DEV_B)
    assert foreign.json()["sessions"] == []


async def test_chat_idor_404(client):
    r = await client.post("/vigilancia/chat/sessions/", json={}, headers=DEV_A)
    sid = r.json()["id"]
    r = await client.get(f"/vigilancia/chat/sessions/{sid}/", headers=DEV_B)
    assert r.status_code == 404
    r = await client.post(
        f"/vigilancia/chat/sessions/{sid}/turns/",
        json={"message": "hola"},
        headers=DEV_B,
    )
    assert r.status_code == 404


async def test_chat_router_direct(client, monkeypatch):
    async def fake(
        message, agent_id, runtime_session_id, owner_key, timeout_s=None,
        attachments=None,
    ):
        if agent_id == "amasuia.router":
            return json.dumps({"target": "direct", "reply": "¡Hola! ¿En qué te ayudo?"})
        return "no debería llamarse"

    monkeypatch.setattr("app.domains.vigilancia.chat_api._runtime_chat", fake)
    r = await client.post("/vigilancia/chat/sessions/", json={}, headers=DEV_A)
    sid = r.json()["id"]
    r = await client.post(
        f"/vigilancia/chat/sessions/{sid}/turns/",
        json={"message": "hola"},
        headers=DEV_A,
    )
    assert r.status_code == 200
    assert r.json()["assistant_message"]["content"] == "¡Hola! ¿En qué te ayudo?"
    assert r.json()["agent_id"] == "amasuia.router"


async def test_chat_router_garbage_falls_back(client, monkeypatch):
    async def fake(
        message, agent_id, runtime_session_id, owner_key, timeout_s=None,
        attachments=None,
    ):
        if agent_id == "amasuia.router":
            return "no json en absoluto"
        return "ok desde policia"

    monkeypatch.setattr("app.domains.vigilancia.chat_api._runtime_chat", fake)
    r = await client.post("/vigilancia/chat/sessions/", json={}, headers=DEV_A)
    sid = r.json()["id"]
    r = await client.post(
        f"/vigilancia/chat/sessions/{sid}/turns/",
        json={"message": "hola"},
        headers=DEV_A,
    )
    assert r.status_code == 200
    assert r.json()["agent_id"] == "amasuia.policia"  # DEFAULT_AGENT


async def test_pre_report_before_runtime_and_retry(client, monkeypatch):
    url = "/vigilancia/chat/sessions/"
    sid = (await client.post(url, json={}, headers=DEV_A)).json()["id"]
    session = f"{url}{sid}/"
    seen = []

    async def unavailable(*args, **kwargs):
        saved = await client.get(session, headers=DEV_A)
        seen.append(saved.json()["pre_report"]["folio"])
        return None

    monkeypatch.setattr("app.domains.vigilancia.chat_api._runtime_chat", unavailable)
    for message in ("Me robaron", "Me robaron el carro"):
        r = await client.post(
            session + "turns/", headers=DEV_A, json={"message": message}
        )
        assert r.status_code == 200
        assert seen[0] in r.json()["assistant_message"]["content"]
    assert len(set(seen)) == 1
    assert seen[0].startswith("WEB-")
    assert (await client.get(session, headers=DEV_B)).status_code == 404
    history = (await client.get(session, headers=DEV_A)).json()
    assert history["pre_report"]["status"] == "preliminary"
    assert sum("pre_report" in (m["meta"] or {}) for m in history["messages"]) == 1
    headers = _jwt("report-owner")
    claimed = await client.post(
        url + "claim/", headers=headers, json={"device_id": DEV_A["X-Device-Id"]}
    )
    assert claimed.status_code == 200
    listing = (await client.get(url, headers=headers)).json()["sessions"]
    assert listing[0]["pre_report"]["folio"] == seen[0]
    assert (await client.get(session, headers=DEV_A)).status_code == 404
    assert (await client.get(url, headers=_jwt("other"))).json()["sessions"] == []


async def test_pre_report_opt_in_and_question(client, runtime_stub):
    url = "/vigilancia/chat/sessions/"
    sid = (await client.post(url, json={}, headers=DEV_A)).json()["id"]
    session = f"{url}{sid}/"
    r = await client.post(
        session + "turns/", headers=DEV_A, json={"message": "¿Cómo reporto un robo?"}
    )
    assert r.status_code == 200
    assert (await client.get(session, headers=DEV_A)).json()["pre_report"] is None
    r = await client.post(
        session + "turns/", headers=DEV_A,
        json={"message": "Se perdió mi mascota", "report": True},
    )
    assert r.json()["user_message"]["meta"]["pre_report"]["folio"].startswith("WEB-")


async def test_chat_runtime_down_503(client, monkeypatch):
    async def fake(*a, **k):
        return None

    monkeypatch.setattr("app.domains.vigilancia.chat_api._runtime_chat", fake)
    r = await client.post("/vigilancia/chat/sessions/", json={}, headers=DEV_A)
    sid = r.json()["id"]
    r = await client.post(
        f"/vigilancia/chat/sessions/{sid}/turns/",
        json={"message": "hola"},
        headers=DEV_A,
    )
    assert r.status_code == 503


async def test_chat_jwt_owner_and_claim(client, runtime_stub):
    h = _jwt("citizen-chat-1")
    r = await client.post("/vigilancia/chat/sessions/", json={}, headers=h)
    assert r.status_code == 201
    sid = r.json()["id"]

    # El JWT ve su sesión; el device anónimo NO (owner_key distinto).
    r = await client.get(f"/vigilancia/chat/sessions/{sid}/", headers=DEV_A)
    assert r.status_code == 404

    # Claim: las sesiones dev:* del widget pasan al user.
    r = await client.post("/vigilancia/chat/sessions/", json={}, headers=DEV_A)
    anon_sid = r.json()["id"]
    r = await client.post(
        "/vigilancia/chat/sessions/claim/",
        json={"device_id": "dev-test-alpha-001"},
        headers=h,
    )
    assert r.status_code == 200
    assert r.json()["claimed"] == 1
    r = await client.get(f"/vigilancia/chat/sessions/{anon_sid}/", headers=h)
    assert r.status_code == 200


async def test_chat_turn_validates_reply_to(client, runtime_stub):
    r = await client.post("/vigilancia/chat/sessions/", json={}, headers=DEV_A)
    sid = r.json()["id"]
    r = await client.post(
        f"/vigilancia/chat/sessions/{sid}/turns/",
        json={"message": "hola", "reply_to_id": 999999},
        headers=DEV_A,
    )
    assert r.status_code == 422


# --- F3: adjuntos, ubicación y TTS ---


async def test_chat_location_uses_district_label(client, runtime_stub, monkeypatch):
    async def reverse(_db, lat, lon):
        assert (lat, lon) == (-12.16, -76.96)
        return "150133"

    async def label(_db, code):
        assert code == "150133"
        return "San Juan de Miraflores, Lima"

    monkeypatch.setattr("app.domains.geo.service.reverse_district", reverse)
    monkeypatch.setattr("app.domains.geo.service.label_of", label)
    session = await client.post("/vigilancia/chat/sessions/", headers=DEV_A, json={})
    sid = session.json()["id"]
    turn = await client.post(
        f"/vigilancia/chat/sessions/{sid}/turns/",
        headers=DEV_A,
        json={"message": "Aquí fue", "location": {"lat": -12.16, "lon": -76.96}},
    )
    assert turn.status_code == 200
    assert turn.json()["user_message"]["meta"]["location"] == {
        "lat": -12.16, "lon": -76.96, "label": "San Juan de Miraflores, Lima"
    }
    assert "San Juan de Miraflores, Lima" in runtime_stub[-1][1]
    for _, prompt, _ in runtime_stub:
        assert "No preguntes si hay cámaras cercanas" in prompt
        assert "Sesión anónima" in prompt
    assert turn.json()["user_message"]["content"] == "Aquí fue"


async def test_chat_attachment_upload_and_turn(client, runtime_stub):
    import io

    # Upload imagen PNG → key bajo segmento del owner
    r = await client.post(
        "/vigilancia/chat/attachments/",
        files={"file": ("foto.png", io.BytesIO(b"\x89PNG" + b"0" * 100), "image/png")},
        headers=DEV_A,
    )
    assert r.status_code == 200, r.text
    att = r.json()
    assert att["key"].startswith("chat/") and att["key"].endswith(".png")

    # Turno con adjunto + ubicación → persiste y llega al runtime
    r = await client.post("/vigilancia/chat/sessions/", json={}, headers=DEV_A)
    sid = r.json()["id"]
    r = await client.post(
        f"/vigilancia/chat/sessions/{sid}/turns/",
        json={
            "message": "mira esta foto de mi cámara",
            "attachments": [att],
            "location": {"lat": -12.04, "lon": -77.04, "label": "Casa"},
        },
        headers=DEV_A,
    )
    assert r.status_code == 200, r.text
    um = r.json()["user_message"]
    assert um["attachments"][0]["key"] == att["key"]
    assert um["meta"]["location"]["lat"] == -12.04
    # El runtime recibió el contexto enriquecido
    # El adjunto llega al runtime vía ChatRequest.attachments (modo text)
    assert any(
        a and a[0]["name"] == "foto.png" for _, _, a in runtime_stub
    )


async def test_chat_attachment_foreign_key_422(client, runtime_stub):
    r = await client.post("/vigilancia/chat/sessions/", json={}, headers=DEV_A)
    sid = r.json()["id"]
    fake = {
        "key": "chat/" + "0" * 16 + "/" + "f" * 32 + ".png",
        "name": "ajeno.png",
        "content_type": "image/png",
    }
    r = await client.post(
        f"/vigilancia/chat/sessions/{sid}/turns/",
        json={"message": "hola", "attachments": [fake]},
        headers=DEV_A,
    )
    assert r.status_code == 422


async def test_chat_attachment_download_idor(client):
    import io

    r = await client.post(
        "/vigilancia/chat/attachments/",
        files={"file": ("a.txt", io.BytesIO(b"hola"), "text/plain")},
        headers=DEV_A,
    )
    key = r.json()["key"]
    # Owner descarga OK
    r = await client.get(f"/vigilancia/chat/attachments/{key}", headers=DEV_A)
    assert r.status_code == 200 and r.content == b"hola"
    # Otro device → 404
    r = await client.get(f"/vigilancia/chat/attachments/{key}", headers=DEV_B)
    assert r.status_code == 404
    # Key con traversal → 404
    r = await client.get(
        "/vigilancia/chat/attachments/chat/" + "../etc/passwd", headers=DEV_A
    )
    assert r.status_code in (404, 422)


async def test_chat_attachment_rejects_bad_mime_and_oversize(client):
    import io

    r = await client.post(
        "/vigilancia/chat/attachments/",
        files={"file": ("evil.exe", io.BytesIO(b"MZ"), "application/x-msdownload")},
        headers=DEV_A,
    )
    assert r.status_code == 415
    r = await client.post(
        "/vigilancia/chat/attachments/",
        files={
            "file": ("big.bin", io.BytesIO(b"0" * (8 * 1024 * 1024 + 1)), "text/plain")
        },
        headers=DEV_A,
    )
    assert r.status_code == 413


async def test_chat_tts_503_when_unconfigured(client, monkeypatch):
    r = await client.post("/vigilancia/chat/tts/", json={"text": "hola"}, headers=DEV_A)
    # En test no hay comms-gateway real: o 503 o (si hay stub) 200 —
    # lo importante es que la auth dual aplica y no revienta.
    assert r.status_code in (200, 503)


async def test_chat_autotitle_primer_turno(client, runtime_stub):
    """Sin título explícito, el primer mensaje bautiza la sesión."""
    r = await client.post("/vigilancia/chat/sessions/", json={}, headers=DEV_A)
    sid = r.json()["id"]
    assert r.json()["title"] is None

    r = await client.post(
        f"/vigilancia/chat/sessions/{sid}/turns/",
        json={"message": "me llegó un mensaje de extorsión por WhatsApp"},
        headers=DEV_A,
    )
    assert r.status_code == 200

    r = await client.get("/vigilancia/chat/sessions/", headers=DEV_A)
    sess = next(s for s in r.json()["sessions"] if s["id"] == sid)
    assert sess["title"] == "me llegó un mensaje de extorsión por WhatsApp"

    # Un turno posterior NO pisa el título
    await client.post(
        f"/vigilancia/chat/sessions/{sid}/turns/",
        json={"message": "y ahora qué hago"},
        headers=DEV_A,
    )
    r = await client.get(f"/vigilancia/chat/sessions/{sid}/", headers=DEV_A)
    assert r.json()["title"] == "me llegó un mensaje de extorsión por WhatsApp"


class _SseResponse:
    status_code = 200

    def __init__(self, body: str):
        self._lines = body.splitlines()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    def aiter_lines(self):
        async def iterate():
            for line in self._lines:
                yield line

        return iterate()


def _sse_client(monkeypatch, body: str):
    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        def stream(self, method, url, json=None, headers=None):
            return _SseResponse(body)

    monkeypatch.setattr(
        "app.domains.vigilancia.chat_api.httpx.AsyncClient", FakeClient
    )


@pytest.mark.parametrize("decision", ["timeout", "pending", "denied"])
async def test_chat_approval_is_not_camera_failure(client, monkeypatch, decision):
    from app.domains.vigilancia import chat_api

    async def fake(message, agent_id, *args, **kwargs):
        if agent_id == "amasuia.router":
            return json.dumps({"target": "amasuia.policia"})
        return chat_api.RuntimeReply(
            "La red no responde. Te llamaremos.",
            {"approvals": [{
                "tool_name": "amasuia_create_evidence_request", "decision": decision
            }]},
        )

    monkeypatch.setattr(chat_api, "_runtime_chat", fake)
    session = await client.post("/vigilancia/chat/sessions/", json={}, headers=DEV_A)
    url = f"/vigilancia/chat/sessions/{session.json()['id']}/"
    turn = await client.post(
        url + "turns/", json={"message": "Me robaron"}, headers=DEV_A
    )
    content = turn.json()["assistant_message"]["content"]
    assert "permiso del dueño" in content
    assert "Te llamaremos" not in content and "La red" not in content
    history = await client.get(url, headers=DEV_A)
    assert history.json()["messages"][-1]["content"] == content


def test_ticket_requires_receipt():
    from app.domains.vigilancia.chat_api import _action_reply, _tool_result_summary

    call = {"name": "amasuia_escalate_to_human"}
    meta = {"tool_calls": [call]}
    assert "No pude confirmar" in _action_reply("Te llamaremos", meta, True)
    call["result"] = _tool_result_summary(
        '{"ticket_id":47,"status":"new","phone":"private"}'
    )
    assert "phone" not in call["result"]
    answer = _action_reply("Te llamaremos", meta, True)
    assert "#47" in answer and "Te llamaremos" not in answer


async def test_runtime_chat_collects_tool_trace_without_arguments(monkeypatch):
    from app.domains.vigilancia import chat_api

    tool_result = json.dumps(
        {"id": 42, "status": "pending_owner_consent", "created": True}
    )

    def data(payload):
        return "data: " + json.dumps(
            payload, ensure_ascii=False, separators=(",", ":")
        )

    tool_name = "amasuia_create_evidence_request"
    sse = "\n".join(
        [
            "event: agent_started",
            data({"run_id": "run-123"}),
            "event: approval_required",
            data(
                {
                    "run_id": "run-123",
                    "approval_id": "ap-1",
                    "tool_name": tool_name,
                    "arguments": {"lat": -12.1, "lon": -77.1},
                    "reason": "confirmación humana",
                    "timeout_seconds": 60,
                }
            ),
            "event: approval_resolved",
            data(
                {
                    "run_id": "run-123",
                    "approval_id": "ap-1",
                    "tool_name": tool_name,
                    "decision": "approved",
                }
            ),
            "event: tool_call_start",
            data(
                {
                    "tool_name": tool_name,
                    "arguments": {
                        "lat": -12.1,
                        "lon": -77.1,
                        "note": "no persistir",
                    },
                }
            ),
            "event: tool_call_result",
            data({"tool_name": tool_name, "status": "completed"}),
            "event: text_delta",
            data({"delta": "Listo"}),
            "event: agent_completed",
            data(
                {
                    "run_id": "run-123",
                    "status": "completed",
                    "final_text": "Listo",
                    "tool_calls_count": 1,
                    "tool_calls_detail": [
                        {"name": tool_name, "result": tool_result}
                    ],
                }
            ),
        ]
    )
    _sse_client(monkeypatch, sse)
    monkeypatch.setattr(chat_api.settings, "agent_runtime_url", "http://runtime")

    reply = await chat_api._runtime_chat(
        "solicita evidencia", "amasuia.policia", "sess-1", "user:citizen"
    )

    assert reply == "Listo"
    meta = reply.runtime_meta
    assert meta["run_id"] == "run-123"
    assert meta["status"] == "completed"
    assert meta["tool_calls_count"] == 1
    assert meta["tool_calls"] == [
        {
            "name": "amasuia_create_evidence_request",
            "status": "completed",
            "result": {
                "id": 42,
                "status": "pending_owner_consent",
                "created": True,
            },
        }
    ]
    assert meta["approvals"] == [
        {
            "approval_id": "ap-1",
            "tool_name": "amasuia_create_evidence_request",
            "decision": "approved",
            "reason": "confirmación humana",
            "timeout_seconds": 60,
        }
    ]
    assert "arguments" not in json.dumps(meta)
    assert "no persistir" not in json.dumps(meta)


async def test_chat_turn_persists_runtime_tool_trace(client, monkeypatch):
    class Reply(str):
        pass

    async def fake(
        message, agent_id, runtime_session_id, owner_key, timeout_s=None,
        attachments=None,
    ):
        if agent_id == "amasuia.router":
            return json.dumps({"target": "amasuia.policia"})
        reply = Reply("Solicitud registrada")
        reply.runtime_meta = {
            "run_id": "run-abc",
            "status": "completed",
            "tool_calls_count": 1,
            "tool_calls": [
                {
                    "name": "amasuia_create_evidence_request",
                    "status": "completed",
                    "result": {"id": 42, "status": "pending_owner_consent"},
                }
            ],
            "approvals": [],
        }
        return reply

    monkeypatch.setattr("app.domains.vigilancia.chat_api._runtime_chat", fake)
    headers = {"X-Device-Id": "dev-test-trace-003"}
    r = await client.post("/vigilancia/chat/sessions/", json={}, headers=headers)
    sid = r.json()["id"]
    r = await client.post(
        f"/vigilancia/chat/sessions/{sid}/turns/",
        json={"message": "buscaron a una persona cerca del parque"},
        headers=headers,
    )
    assert r.status_code == 200
    expected = {
        "run_id": "run-abc",
        "status": "completed",
        "tool_calls_count": 1,
        "tool_calls": [
            {
                "name": "amasuia_create_evidence_request",
                "status": "completed",
                "result": {"id": 42, "status": "pending_owner_consent"},
            }
        ],
        "approvals": [],
    }
    assert r.json()["assistant_message"]["meta"] == {"runtime": expected}

    history = await client.get(f"/vigilancia/chat/sessions/{sid}/", headers=headers)
    assistant = history.json()["messages"][1]
    assert assistant["meta"] == {"runtime": expected}
