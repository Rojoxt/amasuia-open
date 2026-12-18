"""T96/R41: inbound WhatsApp — evidencia ciudadana y solicitudes de
evidencia on-demand (pin de ubicación) vía comms-gateway."""

import pytest
from geoalchemy2 import WKTElement
from sqlalchemy import select

from app.config import settings
from app.domains.vigilancia.models import (
    Camera,
    EvidenceRequest,
    EvidenceRequestTarget,
    ExternalInbound,
    Incident,
    Site,
)

TOKEN = "svc-token-test"
LIMA = {"latitude": -12.0464, "longitude": -77.0428}


def _msg(
    event_id="meta_msg_x1",
    phone="+51982655425",
    ctype="text",
    text="vi algo raro",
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
def _inbound_token(monkeypatch):
    monkeypatch.setattr(settings, "comms_inbound_token", TOKEN)


async def _site_with_phone(db, phone="+51982655425"):
    site = Site(
        owner_user_id="citizen-test-1",
        name="Casa",
        type="home",
        contact_phone=phone,
    )
    db.add(site)
    await db.flush()
    cam = Camera(site_id=site.id, name="Sala", brand="ezviz")
    db.add(cam)
    await db.commit()
    return site


async def test_sin_token_rechazado(client, db):
    r = await client.post("/vigilancia/comms/inbound/", json=_msg())
    assert r.status_code == 401


async def test_remitente_sin_sitio_rechazado(client, db):
    r = await client.post(
        "/vigilancia/comms/inbound/",
        json=_msg(),
        headers={"X-Service-Token": TOKEN},
    )
    assert r.status_code == 202
    assert r.json()["status"] == "rejected"
    row = (await db.execute(select(ExternalInbound))).scalar_one()
    assert row.status == "rejected"
    assert row.incident_id is None


async def test_evidencia_whatsapp_crea_incidente(client, db, monkeypatch):
    await _site_with_phone(db)
    sent = {}

    class FakeComms:
        async def send_whatsapp(self, phone, text):
            sent["reply"] = (phone, text)
            return {}

    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api.get_comms_client", lambda: FakeComms()
    )
    r = await client.post(
        "/vigilancia/comms/inbound/",
        json=_msg(),
        headers={"X-Service-Token": TOKEN},
    )
    assert r.status_code == 202
    body = r.json()
    assert body["status"] == "attached"
    inc = (await db.execute(select(Incident))).scalar_one()
    assert inc.kind == "citizen_report"
    row = (await db.execute(select(ExternalInbound))).scalar_one()
    assert row.incident_id == inc.id
    assert sent["reply"][0] == "+51982655425"
    assert f"#{inc.id}" in sent["reply"][1]


async def test_status_de_entrega_no_genera_reply_ni_incidente(
    client, db, monkeypatch
):
    """Recibo Meta (sent/delivered/read/failed): fila auditable, sin
    incidente ni reply — el bucle status→reply→status de prod 2026-12-10."""
    await _site_with_phone(db)  # remitente CON sitio: el bug era peor aquí
    sent = {}

    class FakeComms:
        async def send_whatsapp(self, phone, text):
            sent["reply"] = (phone, text)
            return {}

    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api.get_comms_client", lambda: FakeComms()
    )
    msg = _msg(event_id="meta_status_wamid_x_failed")
    msg["content"] = {"type": "status", "status": "failed"}
    r = await client.post(
        "/vigilancia/comms/inbound/",
        json=msg,
        headers={"X-Service-Token": TOKEN},
    )
    assert r.status_code == 202
    assert r.json()["status"] == "delivery_status"
    row = (await db.execute(select(ExternalInbound))).scalar_one()
    assert row.status == "delivery_status"
    assert row.incident_id is None
    assert (await db.execute(select(Incident))).scalars().all() == []
    assert "reply" not in sent


async def test_idempotente_event_id(client, db, monkeypatch):
    await _site_with_phone(db)

    class FakeComms:
        async def send_whatsapp(self, phone, text):
            return {}

    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api.get_comms_client", lambda: FakeComms()
    )
    h = {"X-Service-Token": TOKEN}
    r1 = await client.post("/vigilancia/comms/inbound/", json=_msg(), headers=h)
    r2 = await client.post("/vigilancia/comms/inbound/", json=_msg(), headers=h)
    assert r1.json()["status"] == "attached"
    assert r2.json()["status"] == "dup"
    assert (await db.execute(select(Incident))).scalars().all().__len__() == 1


async def test_location_sin_sitio_crea_evidence_request(client, db, monkeypatch):
    """Pin de ubicación de un número NO registrado: no hay incidente
    propio, pero sí solicitud de evidencia a cámaras assist_reports
    cercanas — el consentimiento lo da cada dueño de cámara."""
    sent = {}

    class FakeComms:
        async def send_whatsapp(self, phone, text):
            sent["reply"] = (phone, text)
            return {}

    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api.get_comms_client", lambda: FakeComms()
    )
    r = await client.post(
        "/vigilancia/comms/inbound/",
        json=_msg(
            ctype="location",
            text=None,
            location={"latitude": LIMA["latitude"], "longitude": LIMA["longitude"]},
        ),
        headers={"X-Service-Token": TOKEN},
    )
    assert r.status_code == 202
    assert r.json()["status"] == "evidence_request"
    req = (await db.execute(select(EvidenceRequest))).scalar_one()
    assert req.reporter_sub == "wa:51982655425"
    assert req.reporter_phone == "+51982655425"
    assert req.lat == LIMA["latitude"]
    row = (await db.execute(select(ExternalInbound))).scalar_one()
    assert row.status == "evidence_request"
    assert row.detail["evidence_request_id"] == req.id
    assert sent["reply"][0] == "+51982655425"
    assert "ubicación" in sent["reply"][1]


async def test_location_con_sitio_linkea_incidente_y_target(client, db, monkeypatch):
    """Remitente registrado + pin: se crea el incidente citizen_report
    Y la evidence_request queda ligada a él; la cámara con opt-in
    cercano recibe target encolado."""
    site = Site(
        owner_user_id="citizen-test-1",
        name="Casa",
        type="home",
        contact_phone="+51982655425",
        geom=WKTElement(f"POINT({LIMA['longitude']} {LIMA['latitude']})", srid=4326),
    )
    db.add(site)
    await db.flush()
    cam = Camera(site_id=site.id, name="Sala", brand="ezviz", assist_reports=True)
    db.add(cam)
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
            ctype="location",
            text="necesito evidencia inmediata",
            location={"latitude": LIMA["latitude"], "longitude": LIMA["longitude"]},
        ),
        headers={"X-Service-Token": TOKEN},
    )
    assert r.status_code == 202
    assert r.json()["status"] == "attached"
    inc = (await db.execute(select(Incident))).scalar_one()
    req = (await db.execute(select(EvidenceRequest))).scalar_one()
    assert req.incident_id == inc.id
    assert req.reporter_sub == "citizen-test-1"
    target = (await db.execute(select(EvidenceRequestTarget))).scalar_one()
    assert target.camera_id == cam.id
    assert target.status == "queued"


async def test_location_dedup_mismo_reporter(client, db, monkeypatch):
    """Dos pins del mismo número a <200m en <30min → una sola
    solicitud abierta (dedup del núcleo compartido)."""

    class FakeComms:
        async def send_whatsapp(self, phone, text):
            return {}

    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api.get_comms_client", lambda: FakeComms()
    )
    h = {"X-Service-Token": TOKEN}
    loc = {"latitude": LIMA["latitude"], "longitude": LIMA["longitude"]}
    r1 = await client.post(
        "/vigilancia/comms/inbound/",
        json=_msg(event_id="m1", ctype="location", text=None, location=loc),
        headers=h,
    )
    r2 = await client.post(
        "/vigilancia/comms/inbound/",
        json=_msg(event_id="m2", ctype="location", text=None, location=loc),
        headers=h,
    )
    assert r1.status_code == 202 and r2.status_code == 202
    assert (await db.execute(select(EvidenceRequest))).scalars().all().__len__() == 1


async def test_audio_whatsapp_transcribe_stt(client, db, monkeypatch):
    """Nota de voz ciudadana → STT vía media-gateway enriquece la fila
    (el audio no es E2E; fail-soft si el gateway no responde)."""
    import base64

    from app.core import comms_client as cc_mod
    from app.domains.vigilancia import comms_api

    class FakeResp:
        status_code = 200
        content = b"ID3" + b"\x00" * 200  # mp3-like

    class FakeHttp:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            pass

        async def get(self, url, **kw):
            return FakeResp()

    class FakeMedia:
        configured = True

        async def transcribe_audio(self, audio_b64, filename, language="es"):
            assert base64.b64decode(audio_b64).startswith(b"ID3")
            return "me robaron el celular"

    monkeypatch.setattr(comms_api.httpx, "AsyncClient", FakeHttp)
    monkeypatch.setattr(cc_mod, "get_media_client", lambda: FakeMedia())

    msg = _msg(
        ctype="audio",
        text=None,
    )
    msg["content"]["media"] = {
        "url": "http://gateway/media/abc",
        "mime_type": "audio/ogg",
        "filename": "nota.ogg",
    }
    r = await client.post(
        "/vigilancia/comms/inbound/", json=msg, headers={"X-Service-Token": TOKEN}
    )
    assert r.status_code == 202
    row = (await db.execute(select(ExternalInbound))).scalar_one()
    assert row.text == "me robaron el celular"
    assert row.detail["stt"] == "me robaron el celular"


async def test_audio_sin_gateway_failsoft(client, db):
    """Sin media-gateway configurado el inbound sigue su curso — la
    nota de voz se guarda como cualquier media no descargable."""
    msg = _msg(ctype="audio", text=None)
    msg["content"]["media"] = {
        "url": "http://gateway/media/abc",
        "mime_type": "audio/ogg",
    }
    r = await client.post(
        "/vigilancia/comms/inbound/", json=msg, headers={"X-Service-Token": TOKEN}
    )
    assert r.status_code == 202
    row = (await db.execute(select(ExternalInbound))).scalar_one()
    assert row.status == "rejected"  # remitente sin sitio — igual que texto


def _audio_msg():
    msg = _msg(ctype="audio", text=None)
    msg["content"]["media"] = {
        "url": "http://gateway/media/abc",
        "mime_type": "audio/ogg",
        "filename": "nota.ogg",
    }
    return msg


class _FakeHttpAudio:
    class _Resp:
        status_code = 200
        content = b"ID3" + b"\x00" * 200

    def __init__(self, *a, **k):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        pass

    async def get(self, url, **kw):
        return self._Resp()


async def test_audio_fallback_quechua_a_espanol(client, db, monkeypatch):
    """STT español vacío → quechua transcribe + translate → el
    inbound guarda el texto en español (R45/T106)."""
    import base64

    from app.core import comms_client as cc_mod
    from app.domains.vigilancia import comms_api

    class FakeMedia:
        configured = True

        async def transcribe_audio(self, audio_b64, filename, language="es"):
            return ""  # Whisper no reconoce quechua

    class FakeComms:
        async def quechua_transcribe(self, audio_b64, dialect="quz"):
            assert base64.b64decode(audio_b64).startswith(b"ID3")
            return "llaqtapi saqitaq"

        async def quechua_translate_es(self, text, src_dialect="quz"):
            assert text == "llaqtapi saqitaq"
            return "me robaron en el pueblo"

    monkeypatch.setattr(comms_api.httpx, "AsyncClient", _FakeHttpAudio)
    monkeypatch.setattr(cc_mod, "get_media_client", lambda: FakeMedia())
    monkeypatch.setattr(cc_mod, "get_comms_client", lambda: FakeComms())

    r = await client.post(
        "/vigilancia/comms/inbound/",
        json=_audio_msg(),
        headers={"X-Service-Token": TOKEN},
    )
    assert r.status_code == 202
    row = (await db.execute(select(ExternalInbound))).scalar_one()
    assert row.text == "me robaron en el pueblo"


async def test_audio_quechua_sin_traduccion_prefijo(client, db, monkeypatch):
    """Si la traducción falla pero el STT quechua funcionó, el texto
    se conserva con prefijo de dialecto — nunca se pierde el reporte."""
    from app.core import comms_client as cc_mod
    from app.domains.vigilancia import comms_api

    class FakeMedia:
        configured = True

        async def transcribe_audio(self, audio_b64, filename, language="es"):
            return ""

    class FakeComms:
        async def quechua_transcribe(self, audio_b64, dialect="quz"):
            return "llaqtapi saqitaq"

        async def quechua_translate_es(self, text, src_dialect="quz"):
            raise cc_mod.CommsGatewayError("translate 503")

    monkeypatch.setattr(comms_api.httpx, "AsyncClient", _FakeHttpAudio)
    monkeypatch.setattr(cc_mod, "get_media_client", lambda: FakeMedia())
    monkeypatch.setattr(cc_mod, "get_comms_client", lambda: FakeComms())

    r = await client.post(
        "/vigilancia/comms/inbound/",
        json=_audio_msg(),
        headers={"X-Service-Token": TOKEN},
    )
    assert r.status_code == 202
    row = (await db.execute(select(ExternalInbound))).scalar_one()
    assert row.text == "[quz] llaqtapi saqitaq"


async def test_audio_quechua_failsoft_sin_texto(client, db, monkeypatch):
    """Ambos STT caídos → el inbound sigue sin texto (fail-soft)."""
    from app.core import comms_client as cc_mod
    from app.domains.vigilancia import comms_api

    class FakeMedia:
        configured = True

        async def transcribe_audio(self, audio_b64, filename, language="es"):
            return ""

    class FakeComms:
        async def quechua_transcribe(self, audio_b64, dialect="quz"):
            raise cc_mod.CommsGatewayError("quechua 403 sin scope")

    monkeypatch.setattr(comms_api.httpx, "AsyncClient", _FakeHttpAudio)
    monkeypatch.setattr(cc_mod, "get_media_client", lambda: FakeMedia())
    monkeypatch.setattr(cc_mod, "get_comms_client", lambda: FakeComms())

    r = await client.post(
        "/vigilancia/comms/inbound/",
        json=_audio_msg(),
        headers={"X-Service-Token": TOKEN},
    )
    assert r.status_code == 202
    row = (await db.execute(select(ExternalInbound))).scalar_one()
    assert row.text is None


# ── T107: respuesta por voz en quechua ───────────────────────────


class _FakeCommsTts:
    """Comms fake que graba envíos y cuenta llamadas TTS."""

    def __init__(self, tts_ok=True):
        self.sent_text = []
        self.sent_audio = []
        self.tts_ok = tts_ok
        self.translate_calls = []

    async def quechua_transcribe(self, audio_b64, dialect="quz"):
        return "llaqtapi saqitaq"

    async def quechua_translate_es(self, text, src_dialect="quz"):
        return "me robaron en el pueblo"

    async def quechua_translate(self, text, src_lang, tgt_lang):
        from app.core.comms_client import CommsGatewayError

        self.translate_calls.append((text, src_lang, tgt_lang))
        if not self.tts_ok:
            raise CommsGatewayError("translate 503")
        return "llaqtapim saqisqa"

    async def quechua_synthesize(self, text, dialect="quz"):
        from app.core.comms_client import CommsGatewayError

        if not self.tts_ok:
            raise CommsGatewayError("synthesize 503")
        return "https://s3.example/audio/nota.mp3"

    async def send_whatsapp(self, phone, text):
        self.sent_text.append((phone, text))
        return {"ok": True}

    async def send_whatsapp_audio(self, phone, media_url):
        self.sent_audio.append((phone, media_url))
        return {"ok": True}


class _FakeMediaEs:
    configured = True

    async def transcribe_audio(self, audio_b64, filename, language="es"):
        return "hola"


def _tts_patches(monkeypatch, comms, media=None):
    from app.core import comms_client as cc_mod
    from app.domains.vigilancia import comms_api

    monkeypatch.setattr(comms_api.httpx, "AsyncClient", _FakeHttpAudio)
    monkeypatch.setattr(
        cc_mod, "get_media_client", lambda: media or _FakeMediaEs()
    )
    # _send_reply/_transcribe usan referencias distintas: el helper de
    # audio re-importa get_comms_client dentro de la función, el reply
    # usa el nombre importado a nivel de módulo.
    monkeypatch.setattr(cc_mod, "get_comms_client", lambda: comms)
    monkeypatch.setattr(
        "app.domains.vigilancia.comms_api.get_comms_client", lambda: comms
    )


async def _post_audio_then_text(client, db):
    """Nota de voz + texto siguiente del mismo remitente (sin sitio →
    reply 'no registrado' en ambos casos)."""
    r1 = await client.post(
        "/vigilancia/comms/inbound/",
        json=_audio_msg(),
        headers={"X-Service-Token": TOKEN},
    )
    assert r1.status_code == 202
    msg2 = _msg(event_id="meta_msg_tts2", ctype="text", text="hola?")
    r2 = await client.post(
        "/vigilancia/comms/inbound/", json=msg2, headers={"X-Service-Token": TOKEN}
    )
    assert r2.status_code == 202


async def test_audio_quechua_activa_tts_reply(client, db, monkeypatch):
    """Nota de voz quechua → pref guardada → el siguiente reply sale
    también como nota de voz quechua (T107)."""

    class FakeMediaQ:
        configured = True

        async def transcribe_audio(self, audio_b64, filename, language="es"):
            return ""  # fuerza fallback quechua

    comms = _FakeCommsTts()
    _tts_patches(monkeypatch, comms, media=FakeMediaQ())
    await _post_audio_then_text(client, db)

    # Ambos inbounds (audio + texto) generan reply 'no registrado';
    # la nota de voz del primero ya sale con la pref quechua recién
    # guardada → 2 envíos de audio en total.
    assert comms.sent_text, "el reply de texto debe enviarse siempre"
    assert len(comms.sent_audio) == 2
    assert all(
        url == "https://s3.example/audio/nota.mp3"
        for _, url in comms.sent_audio
    )
    assert len(comms.translate_calls) == 2
    assert all(
        (src, tgt) == ("spa_Latn", "quz_Latn")
        for _, src, tgt in comms.translate_calls
    )


async def test_audio_es_no_activa_tts(client, db, monkeypatch):
    """Nota de voz en español → sin preferencia quechua → solo texto."""
    comms = _FakeCommsTts()
    _tts_patches(monkeypatch, comms)  # FakeMediaEs transcribe 'hola'
    await _post_audio_then_text(client, db)

    assert comms.sent_text
    assert comms.sent_audio == []
    assert comms.translate_calls == []


async def test_tts_falla_reply_texto_intacto(client, db, monkeypatch):
    """Gateway quechua caído al responder → el texto llega igual
    (fail-soft: la confirmación nunca se pierde por la voz)."""

    class FakeMediaQ:
        configured = True

        async def transcribe_audio(self, audio_b64, filename, language="es"):
            return ""

    comms = _FakeCommsTts(tts_ok=False)
    _tts_patches(monkeypatch, comms, media=FakeMediaQ())
    await _post_audio_then_text(client, db)

    assert comms.sent_text
    assert comms.sent_audio == []


async def test_pin_uses_incident_location_not_home(db, client, monkeypatch):
    from unittest.mock import AsyncMock

    from sqlalchemy import func

    site = await _site_with_phone(db)
    site.geom = WKTElement("POINT(-77.2 -12.4)", srid=4326)
    site.district_code = "123456"
    await db.commit()
    district = AsyncMock(return_value="654321")
    monkeypatch.setattr("app.domains.vigilancia.comms_api.reverse_district", district)
    monkeypatch.setattr("app.domains.vigilancia.comms_api._send_reply", AsyncMock())
    response = await client.post(
        "/vigilancia/comms/inbound/",
        json=_msg(ctype="location", text=None, location=LIMA),
        headers={"X-Service-Token": TOKEN},
    )
    assert response.status_code == 202
    district.assert_awaited_once()
    point = await db.execute(
        select(
            Incident.district_code,
            func.ST_X(Incident.geom),
            func.ST_Y(Incident.geom),
        )
    )
    assert point.one() == ("654321", LIMA["longitude"], LIMA["latitude"])
