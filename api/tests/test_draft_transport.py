import json
from unittest.mock import AsyncMock
from urllib.parse import urlsplit

import httpx
from sqlalchemy import select

from app.config import settings
from app.core.comms_client import CommsClient
from app.domains.vigilancia.models import ChatSession, ExternalInbound, Incident
from tests.test_policia_workflow import FakeComms
from tests.test_wa_reports import MINE, PHONE, _as_user
from tests.test_wa_reports import gateway as gateway  # noqa: F401


async def test_document_round_trip(
    gateway, citizen, db, verified_report_phone, monkeypatch
):
    monkeypatch.setattr(settings, "public_api_url", "https://local.test")
    calls = []

    async def send(self, phone, url, ref):
        calls.append((phone, url, ref))
        return {"success": True, "channel": "whatsapp", "message_id": "wamid.sample"}

    monkeypatch.setattr(FakeComms, "send_whatsapp_document", send, raising=False)
    first, _ = await gateway("start", "Me robaron mi bicicleta")
    await gateway("pin", kind="location")
    await gateway("details", "Fue hace cinco minutos")
    await gateway("confirm", "SI")
    await gateway("pdf", "generame un pdf del reporte")
    await gateway("pdf", "generame un pdf del reporte")
    again, _ = await gateway("again", "El que acabaste de crear")
    await gateway("negative", "No quiero que envíes el PDF")
    assert len(calls) == 1 and calls[0][0] == PHONE
    assert first["folio"] == again["folio"] == calls[0][2]
    url = urlsplit(calls[0][1])
    path = url.path + "?" + url.query
    assert (await citizen.get(url.path)).status_code == 403
    from app.core.cache import get_redis
    from app.domains.vigilancia.draft_pdf import cache_key

    key = cache_key(url.query.split("=")[1])
    assert 0 < await get_redis().ttl(key) <= 300
    assert (await citizen.head(path)).status_code == 200
    pdf = await citizen.get(path)
    assert pdf.content.startswith(b"%PDF-")
    assert (await citizen.get(path)).status_code == 403
    web = MINE + first["folio"] + "/pdf/?document=draft"
    assert (await citizen.get(web)).content.startswith(b"%PDF-")
    with _as_user("other"):
        assert (await citizen.get(web)).status_code == 404
    row = await db.scalar(
        select(ExternalInbound).where(ExternalInbound.event_id == "pdf")
    )
    assert row.detail["pdf_status"] == "accepted" and url.query not in str(row.detail)
    assert not await db.scalar(select(Incident))


async def test_unlinked_fail_closed(gateway, db, citizen, monkeypatch):
    monkeypatch.setattr(settings, "public_api_url", "https://local.test")
    send = AsyncMock(return_value={"success": False})
    monkeypatch.setattr(FakeComms, "send_whatsapp_document", send, raising=False)
    await gateway("start", "me robaron")
    _, reply = await gateway("pdf", "PDF")
    assert "No pude confirmar" in reply
    row = await db.scalar(
        select(ExternalInbound).where(ExternalInbound.event_id == "pdf")
    )
    assert row.user_id is None and row.detail["pdf_status"] == "rejected"
    assert (await db.scalar(select(ChatSession))).owner_key.startswith("wa:")
    assert not (await citizen.get(MINE)).json()["items"]
    await gateway("foreign", "PDF", phone="+51999000222")
    assert send.await_count == 1


async def test_send_contract(monkeypatch):
    async def send(self, req, **kwargs):
        body = json.loads(req.content)
        assert body["media"]["filename"] == "borrador-WA-DEMO.pdf"
        assert body["content_type"] == "document" and body["recipient_phone"] == PHONE
        assert body["channel"] == "whatsapp" and req.url.path == "/v1/send"
        return httpx.Response(200, json={"success": True}, request=req)

    monkeypatch.setattr(httpx.AsyncClient, "send", send)
    client = CommsClient()
    assert (
        await client.send_whatsapp_document(PHONE, "https://local.test", "WA-DEMO")
    )["success"]


async def test_voice_media(citizen, monkeypatch):
    import io
    import wave

    from app.config import settings
    from app.domains.vigilancia.voice_media import publish

    monkeypatch.setattr(settings, "public_api_url", "https://test.invalid")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as dest:
        dest.setparams((1, 2, 16000, 0, "NONE", ""))
        dest.writeframes(bytes(32000))
    url = urlsplit(await publish(buf.getvalue()))
    path = url.path + "?" + url.query
    assert (
        await citizen.get(path.replace("voice.mp3", "draft.pdf"))
    ).status_code == 403
    assert (await citizen.head(path)).status_code == 200
    r = await citizen.get(path)
    assert r.headers["content-type"] == "audio/mpeg" and r.content.startswith(b"ID3")
    assert (await citizen.get(path)).status_code == 403


async def test_pdf_and_quechua(gateway, db, verified_report_phone, monkeypatch):
    from app.domains.vigilancia import comms_api

    monkeypatch.setattr(settings, "public_api_url", "https://local.test")
    document = AsyncMock(
        return_value={"success": True, "channel": "whatsapp", "message_id": "pdf"}
    )
    voice = AsyncMock()
    monkeypatch.setattr(FakeComms, "send_whatsapp_document", document, raising=False)
    monkeypatch.setattr(comms_api, "_voice_instructions", voice)
    first, _ = await gateway("initial", "Mi gato se perdió ayer a las 9 de la noche")
    await gateway(
        "both",
        "Hazme un pdf de la denuncia y reapondeme por audio en quechua "
        "como amasuia va a recuperar a mi gato",
    )
    assert document.await_args.args[-1] == first["folio"]
    assert voice.await_args.args[-1] == "quz"
    assert "propietarios" in voice.await_args.args[-2]
    assert not await db.scalar(select(Incident))


async def test_quechua_translation_fallback(monkeypatch):
    from app.core.comms_client import CommsGatewayError
    from app.domains.vigilancia import comms_api

    client = AsyncMock()
    client.quechua_translate.side_effect = CommsGatewayError("texto idéntico")
    monkeypatch.setattr(settings, "agent_runtime_url", "https://invalid")
    alternate = AsyncMock(
        return_value='{"target":"direct","reply":"Maypitaq michiyki?"}'
    )
    monkeypatch.setattr(comms_api, "_agent_chat", alternate)
    result = await comms_api._translate_voice_to_quechua(client, "¿Dónde está tu gato?")
    assert result == "Maypitaq michiyki?"
    assert alternate.await_args.kwargs["shadow"]


async def test_quechua_camera_audio_uses_curated_text(monkeypatch):
    from app.domains.vigilancia import comms_api

    client = AsyncMock()
    client.send_whatsapp_audio.return_value = {"success": True, "message_id": "audio"}
    monkeypatch.setattr(comms_api, "get_comms_client", lambda: client)
    await comms_api._voice_instructions(
        PHONE, PHONE[1:], comms_api.CAMERA_SEARCH_EXPLANATION, "quz"
    )
    client.quechua_translate.assert_not_awaited()
    client.quechua_synthesize.assert_awaited_once_with(
        comms_api.CAMERA_SEARCH_EXPLANATION_QUZ, "quz"
    )
    client.send_whatsapp_audio.assert_awaited_once()


async def test_draft_includes_facts_and_search_status(
    gateway, citizen, verified_report_phone, monkeypatch
):
    from app.domains.vigilancia import draft_pdf

    original = draft_pdf.Canvas
    monkeypatch.setattr(
        draft_pdf, "Canvas", lambda *a, **kw: original(*a, pageCompression=0, **kw)
    )
    first, _ = await gateway("start", "Mi gato se perdió ayer a las 9 de la noche")
    await gateway("name", "Se llama Chocochip")
    await gateway("mark", "No tiene collar")
    await gateway("pin", kind="location")
    r = await citizen.get(MINE + first["folio"] + "/pdf/?document=draft")
    assert r.status_code == 200
    assert b"Chocochip" in r.content and b"No tiene collar" in r.content
    assert b"Objetivo declarado" in r.content and b"20:45" in r.content
    assert b"Sin solicitud registrada para este folio" in r.content
