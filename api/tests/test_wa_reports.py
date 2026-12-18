"""WA → perfil → consentimiento → Edge simulado → lectura privada."""

import base64
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from app.config import settings
from app.domains.vigilancia.models import (
    ChatMessage,
    EvidenceRequest,
    Incident,
    UserProfile,
)
from deploy import service_logs
from tests.test_chat_report_profile import MINE, PHONE
from tests.test_evidence_requests import LIMA, _as_user, _camera, _site_with_agent
from tests.test_policia_workflow import TOKEN, FakeComms, _msg


@pytest.fixture
def gateway(citizen, monkeypatch):
    fake = FakeComms()
    monkeypatch.setattr(settings, "comms_inbound_token", TOKEN)
    monkeypatch.setattr(settings, "agent_runtime_mode", "auto")
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api.get_comms_client", lambda: fake
    )

    async def send(eid, text="", kind="text", media=None, phone=PHONE):
        body = _msg(eid, phone, kind, text, LIMA if kind == "location" else None)
        if media:
            body["content"]["media"] = media
        resp = await citizen.post(
            "/vigilancia/comms/inbound/", json=body, headers={"X-Service-Token": TOKEN}
        )
        assert resp.status_code == 202
        return resp.json(), fake.sent[-1][1]

    return send


def window():
    end = datetime.now(ZoneInfo("America/Lima")) - timedelta(minutes=2)
    return f"BUSCAR {end - timedelta(hours=1):%Y-%m-%d %H:%M} {end:%Y-%m-%d %H:%M}"


async def test_wa_sequence(citizen, gateway, db, verified_report_phone):
    first, reply = await gateway("start", "HOLA ME ROBARON 🥲")
    assert "ubicación" in reply and "denuncia" not in reply
    pin, reply = await gateway("pin", kind="location", phone=PHONE[1:])
    assert "BUSCAR" in reply and "alertamos" not in reply
    video, reply = await gateway(
        "video",
        kind="video",
        media={"caption": "Me robaron mi gato blanco", "url": "https://invalid/video"},
    )
    assert "Conserva el original" in reply
    assert first["folio"] == pin["folio"] == video["folio"]
    assert (await gateway("video"))[0]["status"] == "dup"
    assert not await db.scalar(select(Incident))
    assert not await db.scalar(select(EvidenceRequest))
    messages = (await db.scalars(select(ChatMessage).order_by(ChatMessage.id))).all()
    assert len(messages) == 3 and messages[-1].content.endswith("gato blanco")
    assert messages[-1].meta["media_status"] == "reference_only"
    (item,) = (await citizen.get(MINE)).json()["items"]
    assert item["location_message_id"] == messages[1].id
    assert item["class_hint"] == "cat"
    assert "clave" in (await gateway("missing", window()))[1]
    profile = await db.scalar(select(UserProfile))
    profile.pubkey = "ab" * 32
    await db.commit()
    assert "No se asignaron" in (await gateway("request", window()))[1]
    assert (await citizen.get(MINE)).json()["items"][0]["search_status"] == "no_cameras"
    assert (await db.scalar(select(EvidenceRequest))).class_hint == "cat"
    assert (await gateway("new", "NUEVO REPORTE"))[0]["folio"] != first["folio"]


async def test_unlinked(gateway, citizen, db):
    f, _ = await gateway("rob", "me robaron la bici")
    p, reply = await gateway("loc", "me asaltaron aqui", "location")
    assert f["folio"] == p["folio"] and "VINCULAR" in reply
    assert "VINCULAR" in (await gateway("search", window()))[1]
    assert not await db.scalar(select(EvidenceRequest))
    assert not (await citizen.get(MINE)).json()["items"]


def test_export_sanitized():
    logs = service_logs.group(["WARNING wa_no_targets private-name"])
    assert "wa_no_targets" in str(logs) and "private-name" not in str(logs)


@pytest.mark.parametrize("lost", [False, True])
async def test_real_cipher(gateway, citizen, verified_report_phone, db, lost):
    from nacl import public as nacl
    from nacl.exceptions import CryptoError
    from nacl.secret import SecretBox
    from nacl.utils import random

    key = nacl.PrivateKey.generate()
    profile = await db.scalar(select(UserProfile))
    profile.pubkey = bytes(key.public_key).hex()
    await db.commit()
    with _as_user("camera-owner"):
        site, edge = await _site_with_agent(citizen)
        await _camera(citizen, site, "near")
    await gateway("start", LOST if lost else "me robaron mi gato")
    await gateway("pin", kind="location")
    await gateway("order", window())
    (item,) = (await citizen.get(MINE)).json()["items"]
    req = item["evidence_request_id"]
    assert req and item["search_status"] == "pending"
    queue = "/vigilancia/edge/evidence-requests/"
    assert not (await citizen.get(queue, headers=edge)).json()["requests"]
    with _as_user("camera-owner"):
        (pending,) = (
            await citizen.get("/vigilancia/evidence-requests/pending-consent/")
        ).json()
        target = pending["target_id"]
        decision = await citizen.post(
            f"/vigilancia/evidence-requests/{target}/consent/", json={"approve": True}
        )
        assert decision.status_code == 200
    (job,) = (await citizen.get(queue, headers=edge)).json()["requests"]
    assert job["class_hint"] == "cat"
    content_key = random(32)
    box = SecretBox(content_key)
    data = b"local-test-image" * 20
    encrypted = bytes(box.encrypt(data))
    public = nacl.PublicKey(bytes.fromhex(job["reporter_pubkey"]))
    sealed = nacl.SealedBox(public).encrypt(content_key)
    response = await citizen.post(
        f"{queue}{target}/respond/",
        headers=edge,
        json={
            "outcome": "captured",
            "final": True,
            "enc_scheme": "e2e-v1",
            "wrapped_keys": {"citizen": sealed.hex()},
            "snapshot_b64": base64.b64encode(encrypted).decode(),
        },
    )
    assert response.status_code == 200
    path = f"/vigilancia/evidence-requests/{req}/"
    (match,) = (await citizen.get(path + "evidence/")).json()
    url = f"{path}media/{match['event_id']}/snapshot/"
    payload = (await citizen.get(url)).content
    assert payload == encrypted and data not in payload
    wrapped = bytes.fromhex(match["wrapped_keys"]["citizen"])
    assert SecretBox(nacl.SealedBox(key).decrypt(wrapped)).decrypt(payload) == data
    with pytest.raises(CryptoError):
        nacl.SealedBox(nacl.PrivateKey.generate()).decrypt(wrapped)
    with _as_user("other"):
        assert (await citizen.get(url)).status_code == 404


@pytest.mark.parametrize("message", ["me asaltaron aqui", "me robaron el celular"])
async def test_pin_with_narrative_starts_folio(gateway, db, message):
    pin, reply = await gateway("pin", message, "location")
    assert pin["folio"].startswith("WA-") and "VINCULAR" in reply
    assert not await db.scalar(select(EvidenceRequest))
    assert not await db.scalar(select(Incident))


async def test_link_only_after_verification(
    gateway, citizen, db, verified_report_phone
):
    profile = await db.scalar(select(UserProfile))
    verified = profile.phone_verified_at
    profile.phone_verified_at = None
    await db.commit()
    first, _ = await gateway("pin", "Me robaron", "location")
    profile.phone_verified_at = verified
    await db.commit()
    await gateway("detail", "Un auto")
    assert not (await citizen.get(MINE)).json()["items"]
    await gateway("link", "VINCULAR")
    (item,) = (await citizen.get(MINE)).json()["items"]
    assert item["folio"] == first["folio"]
    assert item["class_hint"] == "car"


async def test_expired_command_and_caption_are_not_orders(
    gateway, db, verified_report_phone
):
    _, reply = await gateway("old", "VINCULAR")
    assert "No hay un reporte activo" in reply
    profile = await db.scalar(select(UserProfile))
    profile.pubkey = "ab" * 32
    await db.commit()
    await gateway("pin", "Me robaron", "location")
    await gateway("media", kind="video", media={"caption": window()})
    assert not await db.scalar(select(EvidenceRequest))
    assert not await db.scalar(select(Incident))


async def test_case_1602_continuity(gateway, citizen, verified_report_phone):
    first, _ = await gateway("start", "Me quitaron el celular")
    pin, _ = await gateway("map", "https://maps.google.com/maps?q=-12.10%2C-77.02&z=17")
    help_msg, _ = await gateway("help", "Estoy aquí, necesito ayuda")
    pdf, answer = await gateway("pdf", "Mandame el reporte en PDF")
    again, correction = await gateway("again", "El que acabaste de crear")
    assert (
        first["folio"]
        == pin["folio"]
        == help_msg["folio"]
        == pdf["folio"]
        == again["folio"]
    )
    assert first["folio"] in answer and "PDF" in answer and first["folio"] in correction
    assert "/mis-incidencias#reportes" in answer
    download = await citizen.get(f"{MINE}{first['folio']}/pdf/")
    assert download.status_code == 200 and download.content.startswith(b"%PDF-")
    (item,) = (await citizen.get(MINE)).json()["items"]
    assert item["location_message_id"] and item["evidence_request_id"] is None


async def test_foreign_map_is_not_a_pin(gateway, citizen, verified_report_phone):
    await gateway("start", "Me robaron el celular")
    await gateway("map", "https://maps.google.com.example.org/maps?q=-12.10%2C-77.02")
    (item,) = (await citizen.get(MINE)).json()["items"]
    assert item["location_message_id"] is None


LOST = "Ayer se perdio mi gatito uu en calle berlin 438 uu"
ADDRESS = (
    "¿Cuál es la latitud y longitud?\n"
    "Calle Berlin 438, Miraflores, Lima, fue anoche a las 7 pm"
)


def test_lima_previous_evening():
    from app.domains.vigilancia.report_intent import proposed_window

    assert (
        proposed_window(ADDRESS, datetime.fromisoformat("2026-12-18T01:30:00+00:00"))
        == "2026-12-16 18:45 2026-12-16 19:15"
    )


@pytest.mark.parametrize("natural", [True, False])
async def test_lost_pet(gateway, citizen, verified_report_phone, db, natural):
    first, answer = await gateway("lost", LOST)
    assert "pin" in answer and "coincidencias" in answer
    for i, text in enumerate(
        ("No puedes buscar en las camaras cercanas? Yo lei que si", ADDRESS)
    ):
        item, answer = await gateway(f"p{i}", text)
        assert item["folio"] == first["folio"] and "pin" in answer
    assert "18:45" in answer
    assert "cifra" in (await gateway("enc", "Dime, como funciona el e2e en amasuia"))[1]
    assert (
        "0 cámaras activas"
        in (await gateway("count", "Cuantas camaras tienen conectadas?"))[1]
    )
    pin, answer = await gateway("pin", kind="location")
    assert pin["folio"] == first["folio"] and "BUSCAR" in answer
    assert not await db.scalar(select(EvidenceRequest))
    profile = await db.scalar(select(UserProfile))
    profile.pubkey = "ab" * 32
    await db.commit()
    await gateway(
        "yes", "haz la búsqueda" if natural else "BUSCAR " + answer.split("BUSCAR ")[1]
    )
    assert (await db.scalar(select(EvidenceRequest))).class_hint == "cat"


async def test_lost_web(client):
    h = {"X-Device-Id": "anon-pet-test-123456"}
    base = "/vigilancia/chat/sessions/"
    sid = (await client.post(base, json={}, headers=h)).json()["id"]
    for msg, expected in [
        (LOST, "WEB-"),
        ("¿Cuántas cámaras tienen conectadas?", "señal"),
        (ADDRESS, "18:45"),
    ]:
        r = await client.post(f"{base}{sid}/turns/", json={"message": msg}, headers=h)
        assert expected in r.json()["assistant_message"]["content"]


async def test_voice_pet(gateway, monkeypatch, db):
    async def transcript(media):
        return "se perdió mi gatito anoche 9pm", "quz"

    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api._transcribe_media", transcript
    )
    first, _ = await gateway(
        "voice", kind="audio", media={"url": "https://invalid/audio"}
    )
    a, answer = await gateway("street", "direccion: Calle Berlin 438, Miraflores.")
    assert a["folio"] == first["folio"] and "Guardé" in answer
    assert "aún no empezó" in (await gateway("go", "haz la busqueda"))[1]
    assert not await db.scalar(select(EvidenceRequest))


async def test_spanish_voice(gateway, monkeypatch):
    from unittest.mock import AsyncMock

    synth = AsyncMock(return_value="https://example.org/audio")
    send = AsyncMock(return_value={"success": True, "message_id": "voice"})
    monkeypatch.setattr(FakeComms, "synthesize_spanish", synth, raising=False)
    monkeypatch.setattr(FakeComms, "send_whatsapp_audio", send, raising=False)
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api._get_lang_pref", AsyncMock(return_value=None)
    )
    first, _ = await gateway("first", LOST)
    await gateway("instructions", "mándame un audio con las indicaciones")
    send.assert_awaited_once()
    assert first["folio"] not in synth.await_args.args[0]
    send.return_value = {"success": False}
    assert "confirmar el audio" in (await gateway("again", "audio"))[1]


async def test_geo_confirmation(
    gateway, monkeypatch, citizen, db, verified_report_phone
):
    from app.domains.vigilancia import address_lookup

    def fake(street, number, district):
        assert (street, number, district) == ("calle berlin", "438", "miraflores")
        return {"latitude": -12.12, "longitude": -77.03, "label": "Calle Berlín 438"}

    monkeypatch.setattr(settings, "location_geocode_key", "test")
    monkeypatch.setattr(address_lookup, "lookup", fake)
    first, _ = await gateway("start", LOST)
    _, reply = await gateway("address", "direccion: Calle Berlin 438, Miraflores.")
    assert "CONFIRMAR UBICACIÓN" in reply and "-12" not in reply
    assert not (await citizen.get(MINE)).json()["items"][0]["location_message_id"]
    item, _ = await gateway("confirmed", "confirmar ubicación")
    assert item["folio"] == first["folio"]
    assert (await citizen.get(MINE)).json()["items"][0]["location_message_id"]
    assert not await db.scalar(select(EvidenceRequest))


def test_geo_ambiguous(monkeypatch):
    from unittest.mock import MagicMock

    from app.domains.vigilancia import address_lookup

    connection = MagicMock()
    monkeypatch.setattr(address_lookup.http.client, "HTTPSConnection", connection)
    r = connection.return_value.getresponse.return_value
    r.status = 200
    for data in (
        b'{"ResultItems":[{},{}]}',
        b'{"ResultItems":[{"PlaceType":"Street","Address":{}}]}',
    ):
        r.read.return_value = data
        assert address_lookup.lookup("calle berlin", "438", "miraflores") is None


async def test_transcribe_contract(monkeypatch):
    from unittest.mock import AsyncMock

    from app.core.comms_client import get_media_client

    client = get_media_client()
    action = AsyncMock(return_value={"success": True, "result": {"text": "hola"}})
    monkeypatch.setattr(client, "_action", action)
    assert await client.transcribe_audio("sample", "test.mp3") == "hola"
    assert action.await_args.args[0] == "transcribe_audio"


def test_address_fragment():
    from app.domains.vigilancia.address_lookup import address_fragment

    assert (
        address_fragment("Gato en Calle Berlín 438, Miraflores, ayer a las 6 pm.")
        == "calle berlin 438, miraflores"
    )
    assert address_fragment("calle uno 1, Lima o calle dos 2, Lima") is None
    assert address_fragment("calle uno 1") is None


async def test_quz_link_audio(gateway, monkeypatch):
    from unittest.mock import AsyncMock

    synth = AsyncMock(return_value="https://example.org/audio")
    send = AsyncMock(return_value={"success": True, "message_id": "voice"})
    monkeypatch.setattr(FakeComms, "quechua_synthesize", synth, raising=False)
    monkeypatch.setattr(FakeComms, "send_whatsapp_audio", send, raising=False)
    await gateway("start", LOST)
    await gateway("pin", kind="location")
    _, text = await gateway("voice", "Mándame un audio en quechua")
    assert "VINCULAR" in text
    assert "VINCULAR" in synth.await_args.args[0]
    send.assert_awaited_once()


async def test_owner_scope(gateway, citizen, db, verified_report_phone):
    from app.domains.vigilancia.models import EvidenceRequestTarget

    profile = await db.scalar(select(UserProfile))
    profile.pubkey = "ab" * 32
    await db.commit()
    site, _ = await _site_with_agent(citizen)
    mine = await _camera(citizen, site)
    with _as_user("other"):
        nearby, _ = await _site_with_agent(citizen)
        await _camera(citizen, nearby)
    await gateway("start", "Se perdio mi gato ayer a las 6 pm")
    await gateway("pin", kind="location")
    await gateway("wrong", "buscar solo en otro")
    assert not await db.scalar(select(EvidenceRequest))
    _, reply = await gateway("own", "buscar solo en Casa")
    assert list(await db.scalars(select(EvidenceRequestTarget.camera_id))) == [mine], (
        reply
    )


async def test_direct_wa_link(gateway, citizen, db):
    from urllib.parse import parse_qs, urlsplit

    from app.domains.vigilancia.models import ExternalInbound

    db.add(UserProfile(sub="citizen-test-1", phone=PHONE[-9:]))
    await db.commit()
    first, _ = await gateway("start", LOST)

    async def issue():
        r = await citizen.post(
            "/vigilancia/me/verify-phone/request/", json={"channel": "whatsapp"}
        )
        assert r.status_code == 201
        return parse_qs(urlsplit(r.json()["whatsapp_url"]).query)["text"][0]

    old = await issue()
    cmd = await issue()
    assert "venció" in (await gateway("old", old))[1]
    assert "venció" in (await gateway("foreign", cmd, phone="+51911111111"))[1]
    assert not (await citizen.get(MINE)).json()["items"]
    _, answer = await gateway("link", cmd)
    assert "vinculado" in answer
    assert (await citizen.get(MINE)).json()["items"][0]["folio"] == first["folio"]
    assert "venció" in (await gateway("replay", cmd))[1]
    assert not await db.scalar(
        select(ExternalInbound).where(ExternalInbound.text == cmd)
    )
    assert not await db.scalar(select(EvidenceRequest))


async def test_short_followup(gateway, db):
    first, _ = await gateway("begin", LOST)
    _, answer = await gateway("pin", kind="location")
    assert "Vincular WhatsApp" in answer
    for i, text in enumerate(
        ("Haz la búsqueda", "BUSCAR SOLO EN Casa Joval", "gracias")
    ):
        _, answer = await gateway(f"help{i}", text)
        assert first["folio"] not in answer and "Ubicación recibida" not in answer
    assert not await db.scalar(select(EvidenceRequest))


async def test_linked_history(gateway, db, verified_report_phone, monkeypatch):
    from unittest.mock import AsyncMock

    from sqlalchemy import update

    from app.domains.vigilancia.models import ChatSession, ExternalInbound

    monkeypatch.setattr(settings, "public_api_url", "https://test.invalid")
    send = AsyncMock(
        return_value={"success": True, "channel": "whatsapp", "message_id": "doc"}
    )
    monkeypatch.setattr(FakeComms, "send_whatsapp_document", send, raising=False)
    old = (await gateway("a", "Me robaron"))[0]["folio"]
    await db.execute(
        update(ExternalInbound).values(
            created_at=datetime.now(ZoneInfo("UTC")) - timedelta(days=2)
        )
    )
    await db.commit()
    await gateway("pdf", "Mándame el reporte en PDF")
    assert send.await_args.args[-1] == old
    current = (await gateway("b", "nuevo reporte"))[0]["folio"]
    listing = (await gateway("list", "Mis reportes"))[1]
    assert listing.index(current) < listing.index(old)
    assert old in (await gateway("p", "El reporte anterior"))[1]
    await gateway("again", "PDF " + old)
    assert send.await_count == 2 and send.await_args.args[-1] == old
    assert current in (await gateway("now", "mi reporte"))[1]
    assert old not in (await gateway("other", "PDF " + old, phone="+51999880002"))[1]
    await db.execute(update(ChatSession).values(owner_key="user:other"))
    await db.commit()
    assert old not in (await gateway("foreign", "PDF " + old))[1]
    assert send.await_count == 2
    assert not await db.scalar(select(EvidenceRequest))


async def test_voice_language_override(gateway, monkeypatch):
    from unittest.mock import AsyncMock

    synth = AsyncMock(return_value="https://example.org/audio")
    send = AsyncMock(return_value={"success": True, "message_id": "voice"})
    monkeypatch.setattr(FakeComms, "synthesize_spanish", synth, raising=False)
    monkeypatch.setattr(FakeComms, "send_whatsapp_audio", send, raising=False)
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api._get_lang_pref", AsyncMock(return_value="quz")
    )
    await gateway("start", "Me robaron")
    await gateway("voice", "Mándame un audio en español")
    send.assert_awaited_once()
    synth.assert_awaited_once()


@pytest.mark.parametrize("days", [1, 8])
async def test_explicit_recovery(gateway, db, verified_report_phone, days):
    from sqlalchemy import update

    from app.domains.vigilancia.models import ExternalInbound

    profile = await db.scalar(select(UserProfile))
    verified = profile.phone_verified_at
    profile.phone_verified_at = None
    await db.commit()
    ref = (await gateway("unlinked", "Me robaron"))[0]["folio"]
    other = (await gateway("foreign", "Me robaron", phone="+51999880002"))[0]["folio"]
    then = datetime.now(ZoneInfo("UTC")) - timedelta(days=days)
    await db.execute(update(ExternalInbound).values(created_at=then))
    await db.execute(update(ChatMessage).values(created_at=then))
    profile.phone_verified_at = verified
    await db.commit()
    assert ref not in (await gateway("list", "mis reportes"))[1]
    assert other not in (await gateway("wrong", "recuperar " + other))[1]
    result = (await gateway("recover", "recuperar " + ref))[1]
    assert (ref in result) == (days == 1)
    assert (ref in (await gateway("after", "mis reportes"))[1]) == (days == 1)
    assert not await db.scalar(select(EvidenceRequest))


async def test_quota_before_media(gateway, db, monkeypatch):
    from unittest.mock import AsyncMock

    from app.domains.vigilancia.comms_api import _wa_quota

    mock = AsyncMock()
    monkeypatch.setattr("app.domains.vigilancia.comms_api._transcribe_media", mock)
    await gateway("start", "Me robaron")
    for text in ["PDF", "Mándame un audio", "Calle Lima 15", "PDF", "audio"]:
        assert await _wa_quota(PHONE.lstrip("+"), "text", text)
    result, _ = await gateway("blocked", kind="audio", media={"url": "https://invalid"})
    assert result["status"] == "rate_limited"
    mock.assert_not_awaited()
    assert await _wa_quota("51999999999", "text", "PDF")


async def test_delivery_alert(citizen, gateway, db, caplog):
    from app.domains.vigilancia.models import ExternalInbound

    body = _msg("failed-event", PHONE, "status")
    body["content"] = {"type": "status", "status": "failed", "error_code": 131026}
    for _ in range(2):
        response = await citizen.post(
            "/vigilancia/comms/inbound/", json=body, headers={"X-Service-Token": TOKEN}
        )
        assert response.status_code == 202
    assert caplog.text.count("wa_delivery_failed") == 1
    assert (await db.scalar(select(ExternalInbound))).detail[
        "delivery_code"
    ] == "131026"
    assert service_logs.classify("ERROR wa_delivery_failed")[1] == "wa_delivery_failed"


async def test_two_independent_accounts(gateway, citizen, db, monkeypatch):
    from unittest.mock import AsyncMock
    from urllib.parse import parse_qs, urlsplit

    from sqlalchemy import update

    from app.domains.vigilancia.models import ExternalInbound

    monkeypatch.setattr(settings, "public_api_url", "https://local.test")
    send = AsyncMock(
        return_value={"success": True, "channel": "whatsapp", "message_id": "doc"}
    )
    monkeypatch.setattr(FakeComms, "send_whatsapp_document", send, raising=False)
    accounts = [("test-a", PHONE), ("test-b", "+51999880002")]
    refs = []
    for user, phone in accounts:
        db.add(UserProfile(sub=user, phone=phone))
        await db.commit()
        refs.append((await gateway(user, "Me robaron", phone=phone))[0]["folio"])
    await db.execute(
        update(ExternalInbound).values(
            created_at=datetime.now(ZoneInfo("UTC")) - timedelta(hours=2)
        )
    )
    await db.commit()
    for index, (user, phone) in enumerate(accounts):
        with _as_user(user):
            r = await citizen.post(
                "/vigilancia/me/verify-phone/request/", json={"channel": "whatsapp"}
            )
            cmd = parse_qs(urlsplit(r.json()["whatsapp_url"]).query)["text"][0]
            assert "vinculado" in (await gateway(user + "link", cmd, phone=phone))[1]
            own, other = refs[index], refs[1 - index]
            assert (
                other
                not in (await gateway(user + "bad", "RECUPERAR " + other, phone=phone))[
                    1
                ]
            )
            assert (
                own in (await gateway(user + "ok", "RECUPERAR " + own, phone=phone))[1]
            )
    for index, (user, phone) in enumerate(accounts):
        with _as_user(user):
            own, other = refs[index], refs[1 - index]
            assert [r["folio"] for r in (await citizen.get(MINE)).json()["items"]] == [
                own
            ]
            await gateway(user + "foreign", "PDF " + other, phone=phone)
            assert send.await_count == index
            await gateway(user + "pdf", "PDF " + own, phone=phone)
            assert send.await_args.args[0] == phone and send.await_args.args[-1] == own
            assert (
                await citizen.get(MINE + other + "/pdf/?document=draft")
            ).status_code == 404
            assert (
                await citizen.get(MINE + own + "/pdf/?document=draft")
            ).content.startswith(b"%PDF-")
    assert not await db.scalar(select(EvidenceRequest))


async def test_chocochi_dialogue(gateway, monkeypatch, verified_report_phone, db):
    from unittest.mock import AsyncMock

    from app.domains.vigilancia import address_lookup, comms_api

    old, _ = await gateway("old", "Me robaron el carro")
    audio = "Se perdió mi gatito Chocochi en Calle Lima 1438 Miraflores. "
    audio += "Perdón, Girón Los Cerrillos 101 Surco."
    monkeypatch.setattr(
        comms_api, "_transcribe_media", AsyncMock(return_value=(audio, "es"))
    )
    lookup = AsyncMock(return_value=None)
    monkeypatch.setattr(address_lookup, "resolve_address", lookup)
    new, _ = await gateway("cat", kind="audio", media={"url": "https://invalid/audio"})
    lookup.assert_awaited_once_with("jiron los cerrillos 101, surco")
    assert new["folio"] != old["folio"]
    assert (await gateway("typo", "nuevo repite"))[0]["folio"] == new["folio"]
    monkeypatch.setattr(settings, "agent_runtime_url", "https://invalid")
    ai = AsyncMock(
        return_value='{"target":"direct","reply":"¿A qué hora viste a tu gato?"}'
    )
    monkeypatch.setattr(comms_api, "_agent_chat", ai)
    _, reply = await gateway("pin", kind="location")
    assert reply == "¿A qué hora viste a tu gato?"
    assert "Chocochi" not in str(ai.await_args)
    same, reply = await gateway("ago", "Buscar hace 3 min")
    assert same["folio"] == new["folio"] and "cifrado" in reply
    assert not await db.scalar(select(EvidenceRequest))


def test_lima_relative():
    from app.domains.vigilancia.wa_dialogue import relative_window

    now = datetime(2026, 12, 18, 0, 5, tzinfo=ZoneInfo("America/Lima"))
    assert (
        relative_window("buscar hace 3 min", now) == "2026-12-17 23:47 2026-12-18 00:05"
    )
    assert (
        relative_window("desde hace 3 minutos", now)
        == "2026-12-18 00:02 2026-12-18 00:05"
    )
    assert not relative_window("hace 0 min", now)


async def test_relative_confirmation(gateway, verified_report_phone, db, monkeypatch):
    from unittest.mock import AsyncMock

    from app.domains.vigilancia import whatsapp_reports

    submit = AsyncMock(return_value={"request_id": 42, "status": "pending"})
    monkeypatch.setattr(whatsapp_reports, "submit_search", submit)
    profile = await db.scalar(select(UserProfile))
    profile.pubkey = "ab" * 32
    await db.commit()
    await gateway("lost", "se perdió mi gatito")
    await gateway("pin", kind="location")
    _, question = await gateway("when", "Buscar hace tres minutos")
    assert "¿Busco" in question
    submit.assert_not_awaited()
    await gateway("yes", "Sí")
    submit.assert_awaited_once()
    assert submit.await_args.args[3].class_hint == "cat"


async def test_ai_never_requests_pin(monkeypatch):
    from unittest.mock import AsyncMock

    from app.domains.vigilancia.wa_dialogue import guided_reply

    monkeypatch.setattr(settings, "agent_runtime_url", "https://invalid")
    ai = AsyncMock(
        return_value='{"target":"direct","reply":"¿PIN de WhatsApp del lugar?"}'
    )
    monkeypatch.setattr("app.domains.vigilancia.comms_api._agent_chat", ai)
    assert await guided_reply({"ask_next": "pin"}, "mapa") == "mapa"


async def test_free_dialogue(gateway, db, verified_report_phone, monkeypatch):
    import json
    from unittest.mock import AsyncMock

    from app.domains.vigilancia import comms_api

    monkeypatch.setattr(settings, "agent_runtime_url", "https://invalid")
    first_reply = "¿Dónde viste a Chocochi por última vez?"
    second = "¿Llevaba algo que lo distinga de otros gatos?"
    ai = AsyncMock(
        side_effect=[
            json.dumps(
                {
                    "caso": True,
                    "categoria": "cat",
                    "hora": "hace tres minutos",
                    "respuesta": first_reply,
                }
            ),
            json.dumps(
                {
                    "caso": True,
                    "categoria": "cat",
                    "hora": "hace cinco horas",
                    "nuevo": True,
                    "separar": "otro incidente",
                    "respuesta": second,
                }
            ),
            json.dumps(
                {
                    "caso": True,
                    "respuesta": "Ya activé las cámaras y confirmé tu denuncia.",
                }
            ),
        ]
    )
    monkeypatch.setattr(comms_api, "_agent_chat", ai)
    a, reply = await gateway(
        "story",
        "Mi michi Chocochi salió hace tres minutos, no lo veo. Mi celular 999888777",
    )
    assert first_reply in reply and a["folio"]
    b, reply = await gateway("follow", "En el parque, es gris")
    assert b["folio"] == a["folio"] and reply == second
    prompt = ai.await_args.args[0]
    assert "Chocochi" in prompt and first_reply in prompt and "999888777" not in prompt
    assert ai.await_args.kwargs["shadow"]
    first = await db.scalar(select(ChatMessage).order_by(ChatMessage.id))
    assert first.meta["pre_report"]["class_hint"] == "cat"
    assert first.meta["pre_report"]["window"]
    _, response = await gateway("color", "Lleva un collar verde")
    assert "Ya activé" not in response
    assert not await db.scalar(select(EvidenceRequest))


async def test_chocochip_confirmation_without_pin(gateway, db, verified_report_phone):
    item, _ = await gateway(
        "lost", "Mi gato Chocochip se perdió ayer a las 9 de la noche en Miraflores"
    )
    messages = ("no tiene collar ni nadie lo vio", "Dale", "Confirmo")
    for i, message in enumerate(messages):
        followup, answer = await gateway(f"follow-{i}", message)
        assert followup["folio"] == item["folio"]
        if i:
            assert "Comparte en el mapa" in answer
    first = await db.scalar(select(ChatMessage).order_by(ChatMessage.id))
    assert "20:45" in first.meta["pre_report"]["window"]
    assert not await db.scalar(select(EvidenceRequest))


async def test_confirmed_wa_search_notifies_owner(
    gateway, citizen, db, verified_report_phone
):
    from app.domains.vigilancia.models import Alert

    profile = await db.scalar(select(UserProfile))
    profile.pubkey = "ab" * 32
    await db.commit()
    consent_url = "/vigilancia/evidence-requests/pending-consent/"
    with _as_user("sjm-test-owner"):
        site, edge = await _site_with_agent(citizen)
        cam_a = await _camera(citizen, site, "SJM ensayo A")
        cam_b = await _camera(citizen, site, "SJM ensayo B")
    await gateway("story", "Se perdió mi gato blanco")
    await gateway("pin", kind="location")
    _, proposed = await gateway("when", "Buscar hace tres minutos")
    assert "¿Busco" in proposed
    assert not await db.scalar(select(EvidenceRequest))
    _, confirmed = await gateway("approve", "Confirmo")
    request = await db.scalar(select(EvidenceRequest))
    assert request.status == "pending" and f"#{request.id}" in confirmed
    result = (await citizen.get(MINE)).json()["items"][0]
    assert result["evidence_request_id"] == request.id
    assert (await citizen.get(consent_url)).json() == []
    queue = "/vigilancia/edge/evidence-requests/"
    assert not (await citizen.get(queue, headers=edge)).json()["requests"]
    alerts = (
        await db.scalars(
            select(Alert).where(Alert.payload["user_id"].astext == "sjm-test-owner")
        )
    ).all()
    assert len(alerts) == 1
    assert str(request.id) in str(alerts[0].payload)
    with _as_user("sjm-test-owner"):
        pending = (await citizen.get(consent_url)).json()
        assert {t["camera_id"] for t in pending} == {cam_a, cam_b}
        target = pending[0]["target_id"]
    consent = f"/vigilancia/evidence-requests/{target}/consent/"
    assert (await citizen.post(consent, json={"approve": True})).status_code == 404
    with _as_user("sjm-test-owner"):
        assert (await citizen.post(consent, json={"approve": True})).status_code == 200
    assert len((await citizen.get(queue, headers=edge)).json()["requests"]) == 1


async def test_wa_live_signed_result(gateway, citizen, db, verified_report_phone):
    import hashlib
    from datetime import UTC, datetime

    from nacl.public import PrivateKey, SealedBox
    from nacl.secret import SecretBox
    from nacl.signing import SigningKey

    from app.domains.vigilancia import evidence
    from app.domains.vigilancia.models import Agent, Alert, Camera

    key = PrivateKey.generate()
    profile = await db.scalar(select(UserProfile))
    profile.pubkey = bytes(key.public_key).hex()
    await db.commit()
    signing = SigningKey.generate()
    with _as_user("live-owner"):
        site, headers = await _site_with_agent(citizen)
        camera = await _camera(citizen, site, "Cochera simulada")
        agent = await db.scalar(select(Agent).where(Agent.site_id == site))
        cam = await db.get(Camera, camera)
        cam.agent_id = agent.id
        await db.commit()
        heartbeat = await citizen.post(
            "/vigilancia/edge/heartbeat/",
            json={
                "caps": {
                    "evidence_pubkey": bytes(signing.verify_key).hex(),
                    "live_search_v1": True,
                }
            },
            headers=headers,
        )
        assert heartbeat.status_code == 200
    await gateway("report", "Se perdió mi gato blanco")
    await gateway("pin", kind="location")
    _, prompt = await gateway("live", "Busca en vivo un gato blanco")
    assert "¿Solicito" in prompt and not await db.scalar(select(EvidenceRequest))
    _, confirmed = await gateway("yes", "Confirmo")
    req = await db.scalar(select(EvidenceRequest))
    assert req and req.search_mode == "live", confirmed
    owner_alert = await db.scalar(
        select(Alert).where(
            Alert.payload["type"].astext == "retro_consent",
            Alert.payload["user_id"].astext == "live-owner",
        )
    )
    assert owner_alert is not None
    queue = "/vigilancia/edge/evidence-requests/"
    assert not (await citizen.get(queue, headers=headers)).json()["requests"]
    with _as_user("live-owner"):
        targets = (
            await citizen.get("/vigilancia/evidence-requests/pending-consent/")
        ).json()
        assert len(targets) == 1
        target = targets[0]["target_id"]
        result = await citizen.post(
            f"/vigilancia/evidence-requests/{target}/consent/", json={"approve": True}
        )
        assert result.status_code == 200
    (order,) = (await citizen.get(queue, headers=headers)).json()["requests"]
    assert order["color_hint"] == "white" and order["status"] == "consented"
    assert order["requester_pubkey"] == profile.pubkey
    box = SecretBox(b"x" * 32)
    image = base64.b64encode(box.encrypt(b"test-frame")).decode()
    desc = base64.b64encode(box.encrypt(b"Posible gato blanco en Cochera")).decode()
    stamp = datetime.now(UTC)
    obj = {
        "class": "cat",
        "request_id": req.id,
        "search_mode": "live",
        "description_ciphertext": desc,
    }
    digest = evidence.content_hash(
        camera,
        stamp,
        "ondemand_request",
        [obj],
        hashlib.sha256(image.encode()).hexdigest(),
    )
    reply = {
        "snapshot_b64": image,
        "description_ciphertext": desc,
        "enc_scheme": "e2e-v1",
        "wrapped_keys": {"citizen": SealedBox(key.public_key).encrypt(box._key).hex()},
        "ts": stamp.isoformat(),
        "signature_sha256": digest,
        "signature_ed25519": signing.sign(digest.encode()).signature.hex(),
    }
    url = f"/vigilancia/edge/evidence-requests/{target}/respond/"
    tampered = {**reply, "description_ciphertext": image}
    assert (await citizen.post(url, json=tampered, headers=headers)).status_code == 400
    assert (await citizen.post(url, json=reply, headers=headers)).status_code == 200
    endpoint = f"/vigilancia/evidence-requests/{req.id}/evidence/"
    (item,) = (await citizen.get(endpoint)).json()
    cipher = base64.b64decode(item["description_ciphertext"])
    assert box.decrypt(cipher) == b"Posible gato blanco en Cochera"
    media = f"/vigilancia/evidence-requests/{req.id}/media/{item['event_id']}/snapshot/"
    assert box.decrypt((await citizen.get(media)).content) == b"test-frame"
    with _as_user("live-outsider"):
        assert (await citizen.get(endpoint)).status_code in (403, 404)
    alert = await db.scalar(
        select(Alert).where(Alert.payload["type"].astext == "live_result")
    )
    assert alert is not None
