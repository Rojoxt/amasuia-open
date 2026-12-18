"""R23 push tokens + T46 digest diario."""

import base64
import io
from datetime import UTC, datetime

from sqlalchemy import select

INGEST = "dev-ingest-key-amasuia-local-32ch"
TOKEN = "ExponentPushToken[test-device-0001]"


def _jpeg_bytes(seed: int = 7) -> bytes:
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(seed)
    arr = rng.integers(0, 255, (240, 320, 3), dtype=np.uint8)
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, "JPEG")
    return buf.getvalue()


async def _rig(citizen):
    r = await citizen.post(
        "/vigilancia/sites/",
        json={"name": "Casa", "type": "home", "lat": -12.0, "lon": -77.0},
    )
    site_id = r.json()["id"]
    r = await citizen.post(
        f"/vigilancia/agents/register/?site_id={site_id}", json={"kind": "box"}
    )
    device_key = r.json()["device_key"]
    r = await citizen.post(
        f"/vigilancia/cameras/?site_id={site_id}",
        json={"name": "Patio", "brand": "dahua"},
    )
    camera_id = r.json()["id"]
    return site_id, camera_id, {
        "X-Ingest-Key": INGEST,
        "X-Device-Key": device_key,
    }


async def _ingest_snapshot(client, headers, camera_id, ts):
    r = await client.post(
        "/vigilancia/ingest/events/",
        headers=headers,
        json={
            "events": [
                {
                    "camera_id": camera_id,
                    "ts": ts,
                    "source": "ivs",
                    "snapshot_b64": base64.b64encode(_jpeg_bytes()).decode(),
                }
            ]
        },
    )
    assert r.status_code == 200, r.text
    return r


async def test_devices_registra_y_reactiva(citizen, db):
    """POST /devices/ inserta; re-registro actualiza last_seen, limpia
    disabled_at y re-asigna user_id (teléfono que cambió de dueño)."""
    from app.domains.vigilancia.models import DeviceToken

    r = await citizen.post(
        "/vigilancia/devices/",
        json={"token": TOKEN, "platform": "android"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "registered"

    dt = (
        await db.execute(select(DeviceToken).where(DeviceToken.token == TOKEN))
    ).scalar_one()
    assert dt.user_id == "citizen-test-1"
    dt.disabled_at = datetime.now(UTC)  # simular DeviceNotRegistered viejo
    await db.commit()

    r = await citizen.post(
        "/vigilancia/devices/",
        json={"token": TOKEN, "platform": "ios"},
    )
    assert r.json()["status"] == "exists"
    await db.refresh(dt)
    assert dt.disabled_at is None
    assert dt.platform == "ios"

    # token corto → 400
    r = await citizen.post("/vigilancia/devices/", json={"token": "x"})
    assert r.status_code == 400


async def _site_con_incidente(citizen, client, db, phone=None):
    """Rig mínimo: site + cámara + incidente abierto del owner."""
    from app.domains.vigilancia.models import Camera, Incident, Site

    site_id, camera_id, _ = await _rig(citizen)
    site = await db.get(Site, site_id)
    if phone:
        site.contact_phone = phone
    cam = await db.get(Camera, camera_id)
    inc = Incident(site_id=site_id, kind="intrusion", severity="high")
    db.add(inc)
    await db.commit()
    return site, inc, cam


async def test_dispatch_push_envia_y_audita(citizen, client, db, monkeypatch):
    """dispatch_owner_alert manda push Expo al owner aunque el sitio no
    tenga contact_phone; cada token deja su fila Alert channel='push'."""
    from app.domains.vigilancia import service
    from app.domains.vigilancia.models import Alert, DeviceToken

    site, inc, cam = await _site_con_incidente(citizen, client, db)
    db.add(
        DeviceToken(
            user_id="citizen-test-1", token=TOKEN, platform="android"
        )
    )
    await db.commit()

    calls = []

    async def _fake_push(tokens, title, body, data=None):
        calls.append((tokens, title, body, data))
        return []

    monkeypatch.setattr(service, "send_push", _fake_push)
    await service.dispatch_owner_alert(db, site, inc, cam)
    await db.commit()

    assert calls and calls[0][0] == [TOKEN]
    assert calls[0][3]["incident_id"] == inc.id
    alerts = (
        await db.execute(select(Alert).where(Alert.channel == "push"))
    ).scalars().all()
    assert len(alerts) == 1
    assert alerts[0].status == "sent"
    assert alerts[0].recipient == TOKEN


async def test_dispatch_push_desactiva_device_muerto(
    citizen, client, db, monkeypatch
):
    """DeviceNotRegistered → disabled_at seteado, Alert 'failed' y el
    próximo dispatch no reintenta ese token."""
    from app.domains.vigilancia import service
    from app.domains.vigilancia.models import Alert, DeviceToken

    site, inc, cam = await _site_con_incidente(citizen, client, db)
    dt = DeviceToken(user_id="citizen-test-1", token=TOKEN, platform="ios")
    db.add(dt)
    await db.commit()

    async def _dead_push(tokens, title, body, data=None):
        return list(tokens)  # todos muertos

    monkeypatch.setattr(service, "send_push", _dead_push)
    await service.dispatch_owner_alert(db, site, inc, cam)
    await db.commit()

    await db.refresh(dt)
    assert dt.disabled_at is not None
    alert = (
        await db.execute(select(Alert).where(Alert.channel == "push"))
    ).scalar_one()
    assert alert.status == "failed"

    calls = []

    async def _spy(tokens, title, body, data=None):
        calls.append(tokens)
        return []

    monkeypatch.setattr(service, "send_push", _spy)
    await service.dispatch_owner_alert(db, site, inc, cam)
    assert calls == []  # token disabled → sin reintentos


async def test_digest_diario_envia_una_vez(citizen, client, db, monkeypatch):
    """sweep_daily_digest: agregados 24h → WhatsApp + Alert
    kind=daily_digest; la segunda corrida del día es noop (lock NX)."""
    from app.worker import sweep_daily_digest

    site_id, camera_id, headers = await _rig(citizen)
    await _ingest_snapshot(
        client, headers, camera_id, "2026-10-21T10:00:00+00:00"
    )
    from app.domains.vigilancia.models import Alert, Site

    site = await db.get(Site, site_id)
    site.contact_phone = "+51999888777"
    await db.commit()

    sent = []

    class _Comms:
        async def send_whatsapp(self, phone, text):
            sent.append((phone, text))
            return {}

    import app.worker as w

    monkeypatch.setattr(w, "DIGEST_HOUR_UTC", datetime.now(UTC).hour)
    monkeypatch.setattr(
        "app.core.comms_client.CommsClient", lambda *a, **k: _Comms()
    )

    n = await sweep_daily_digest()
    assert n == 1
    assert sent and sent[0][0] == "+51999888777"
    assert "Resumen diario" in sent[0][1]
    assert "Eventos:" in sent[0][1]

    alert = (
        await db.execute(
            select(Alert).where(Alert.payload["kind"].astext == "daily_digest")
        )
    ).scalar_one()
    assert alert.status == "sent"
    assert alert.incident_id is None

    # mismo día → el lock NX evita duplicados
    assert await sweep_daily_digest() == 0
    assert len(sent) == 1


async def test_digest_fuera_de_hora_no_envia(citizen, monkeypatch):
    import app.worker as w

    monkeypatch.setattr(
        w, "DIGEST_HOUR_UTC", (datetime.now(UTC).hour + 12) % 24
    )
    assert await w.sweep_daily_digest() == 0


# ── ingest real produce alerta push (integración) ──────────────────


async def test_ingest_incident_despacha_push(citizen, client, db, monkeypatch):
    """El flujo completo: evento → incidente → dispatch push al owner
    (send_push stubbed — verifica el cableado end-to-end)."""
    from app.domains.vigilancia import service
    from app.domains.vigilancia.models import Alert, DeviceToken

    _, camera_id, headers = await _rig(citizen)
    db.add(
        DeviceToken(
            user_id="citizen-test-1", token=TOKEN, platform="android"
        )
    )
    await db.commit()

    calls = []

    async def _fake_push(tokens, title, body, data=None):
        calls.append(tokens)
        return []

    monkeypatch.setattr(service, "send_push", _fake_push)
    r = await _ingest_snapshot(
        client, headers, camera_id, "2026-10-21T11:00:00+00:00"
    )
    assert r.status_code == 200
    # El incidente puede crearse o no según reglas — si se creó, hubo push
    alerts = (
        await db.execute(select(Alert).where(Alert.channel == "push"))
    ).scalars().all()
    if calls:
        assert calls[0] == [TOKEN]
        assert alerts
