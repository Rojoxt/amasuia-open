"""Tests de módulos edge (heartbeat/config) y staff (verify-queue,
authorities, municipal feed, audit)."""

from datetime import UTC, datetime

ADMIN = {"X-Admin-API-Key": "dev-admin-key-amasuia-local-32chars"}
INGEST = "dev-ingest-key-amasuia-local-32ch"


async def _site_agent_camera(citizen) -> tuple[int, int, dict]:
    r = await citizen.post(
        "/vigilancia/sites/",
        json={
            "name": "Negocio",
            "type": "business",
            "lat": -12.05,
            "lon": -77.04,
            "district_code": "150106",
            "municipal_opt_in": True,
            "contact_phone": "+51999000222",
        },
    )
    site_id = r.json()["id"]
    r = await citizen.post(
        f"/vigilancia/agents/register/?site_id={site_id}",
        json={"kind": "box", "model": "RK3568"},
    )
    agent_id, device_key = r.json()["agent_id"], r.json()["device_key"]
    r = await citizen.post(
        f"/vigilancia/cameras/?site_id={site_id}",
        json={"name": "Cam tienda", "brand": "dahua", "has_audio": True},
    )
    camera_id = r.json()["id"]
    headers = {"X-Ingest-Key": INGEST, "X-Device-Key": device_key}
    return camera_id, agent_id, headers


# ---------------- edge --------------------------------------------------


async def test_edge_heartbeat_updates_status(citizen, db):
    camera_id, agent_id, headers = await _site_agent_camera(citizen)
    r = await citizen.post(
        "/vigilancia/edge/heartbeat/",
        json={"firmware_ver": "1.0.0", "caps": {"audio": True}},
        headers=headers,
    )
    assert r.status_code == 200
    assert r.json()["agent_id"] == agent_id

    from app.domains.vigilancia.models import Agent

    agent = await db.get(Agent, agent_id)
    assert agent.status == "online"
    assert agent.firmware_ver == "1.0.0"
    assert agent.caps["audio"] is True
    assert agent.last_seen_at is not None


async def test_edge_config_returns_cameras_rules(citizen):
    camera_id, agent_id, headers = await _site_agent_camera(citizen)
    # regla sobre la cámara
    await citizen.post(
        f"/vigilancia/cameras/{camera_id}/rules/",
        json={"kind": "zone", "config": {"polygon": [[0, 0], [1, 1]]}},
    )
    r = await citizen.get("/vigilancia/edge/config/", headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert body["site_id"] > 0
    cam = body["cameras"][0]
    assert cam["id"] == camera_id
    assert cam["has_audio"] is True
    assert cam["rules"][0]["kind"] == "zone"
    # models_pubkey viaja en la config — el edge (en especial la app
    # Android) verifica la firma del manifiesto OTA con ella.
    assert "models_pubkey" in body


# ---------------- staff --------------------------------------------------


async def test_verify_queue_flow(citizen, db):
    """Evento severidad alta → verify_queue; decisión confirmed."""
    camera_id, _, headers = await _site_agent_camera(citizen)
    ev = {
        "camera_id": camera_id,
        "ts": datetime.now(UTC).isoformat(),
        "source": "audio_fused",
        "objects": [{"class": "person", "score": 0.9}],
        "audio_hits": [{"class": "gunshot", "score": 0.9}],
        "signature_sha256": "a1" * 32,
    }
    await citizen.post(
        "/vigilancia/ingest/events/", json={"events": [ev]}, headers=headers
    )
    r = await citizen.get("/vigilancia/staff/verify-queue/", headers=ADMIN)
    assert r.status_code == 200
    items = r.json()
    assert len(items) == 1
    assert items[0]["severity"] == "low" or items[0]["severity"] in (
        "low",
        "med",
        "high",
    )
    qid = items[0]["id"]
    r = await citizen.post(
        f"/vigilancia/staff/verify-queue/{qid}/decision/",
        json={"decision": "confirmed"},
        headers=ADMIN,
    )
    assert r.status_code == 200
    assert r.json()["status"] == "confirmed"


async def test_authorities_crud_and_nearby(citizen):
    r = await citizen.post(
        "/vigilancia/staff/authorities/",
        json={
            "kind": "serenazgo",
            "name": "Serenazgo SJL",
            "lat": -11.98,
            "lon": -76.99,
        },
        headers=ADMIN,
    )
    assert r.status_code == 200
    r = await citizen.get(
        "/vigilancia/authorities/nearby/?lat=-11.98&lon=-76.99&radius_m=5000",
        headers=ADMIN,
    )
    assert r.status_code == 200
    assert any(a["name"] == "Serenazgo SJL" for a in r.json())


async def test_municipal_feed_requires_agreement(citizen):
    """Sin convenio → 403; con convenio + opt-in → feed."""
    camera_id, _, headers = await _site_agent_camera(citizen)
    r = await citizen.get(
        "/vigilancia/staff/municipal/feed/?district_code=150106",
        headers=ADMIN,
    )
    assert r.status_code == 403

    await citizen.post(
        "/vigilancia/staff/agreements/",
        json={
            "district_code": "150106",
            "municipality_name": "Municipalidad de SJL",
            "legal_basis": "ley30120",
        },
        headers=ADMIN,
    )
    # generar incidente
    ev = {
        "camera_id": camera_id,
        "ts": datetime.now(UTC).isoformat(),
        "source": "ivs",
        "signature_sha256": "b2" * 32,
    }
    await citizen.post(
        "/vigilancia/ingest/events/", json={"events": [ev]}, headers=headers
    )
    r = await citizen.get(
        "/vigilancia/staff/municipal/feed/?district_code=150106",
        headers=ADMIN,
    )
    assert r.status_code == 200
    assert len(r.json()["incidents"]) == 1


async def test_device_token_register(citizen):
    r = await citizen.post(
        "/vigilancia/devices/",
        json={"token": "fcm-token-" + "x" * 30, "platform": "android"},
    )
    assert r.status_code == 200
    assert r.json()["status"] == "registered"
    # mismo token → exists
    r2 = await citizen.post(
        "/vigilancia/devices/",
        json={"token": "fcm-token-" + "x" * 30},
    )
    assert r2.json()["status"] == "exists"


async def test_owner_whatsapp_dispatched(citizen, db, monkeypatch):
    """Con contact_phone, se crea Alert y se llama a comms-gateway."""
    calls = []

    class FakeComms:
        async def send_whatsapp(self, phone, text):
            calls.append((phone, text))

    from app.domains.vigilancia import service

    monkeypatch.setattr(service, "CommsClient", lambda: FakeComms())
    camera_id, _, headers = await _site_agent_camera(citizen)
    ev = {
        "camera_id": camera_id,
        "ts": datetime.now(UTC).isoformat(),
        "source": "ivs",
        "objects": [{"class": "person", "score": 0.9}],
        "signature_sha256": "c3" * 32,
    }
    r = await citizen.post(
        "/vigilancia/ingest/events/", json={"events": [ev]}, headers=headers
    )
    assert r.json()["accepted"] == 1
    assert calls and calls[0][0] == "+51999000222"
    assert "Amasuia" in calls[0][1]


async def test_tracking_session_lifecycle(citizen, db):
    """Incidente → track → session active → lost."""
    camera_id, _, headers = await _site_agent_camera(citizen)
    ev = {
        "camera_id": camera_id,
        "ts": datetime.now(UTC).isoformat(),
        "source": "ivs",
        "objects": [{"class": "person", "score": 0.9}],
        "signature_sha256": "d4" * 32,
    }
    await citizen.post(
        "/vigilancia/ingest/events/", json={"events": [ev]}, headers=headers
    )
    inc_id = (await citizen.get("/vigilancia/incidents/", headers=ADMIN)).json()[0][
        "id"
    ]
    r = await citizen.post(
        f"/vigilancia/staff/incidents/{inc_id}/track/",
        json={"subject_attrs": {"class": "person", "color": "rojo"}},
        headers=ADMIN,
    )
    assert r.status_code == 200, r.text
    sid = r.json()["session_id"]

    # incident queda en tracking
    inc = (await citizen.get(f"/vigilancia/incidents/{inc_id}/", headers=ADMIN)).json()
    assert inc["status"] == "tracking"

    # sesión aparece en tracking del incidente
    t = await citizen.get(f"/vigilancia/incidents/{inc_id}/tracking/", headers=ADMIN)
    assert len(t.json()["sessions"]) == 1
    assert t.json()["sessions"][0]["subject_attrs"]["color"] == "rojo"

    # marcar lost
    r = await citizen.post(f"/vigilancia/staff/tracking/{sid}/lost/", headers=ADMIN)
    assert r.status_code == 200
    assert r.json()["status"] == "lost"


async def test_live_view_requires_online_agent(citizen, db):
    camera_id, agent_id, headers = await _site_agent_camera(citizen)
    # agent aún no ha hecho heartbeat → provisioning → denied
    r = await citizen.post(
        f"/vigilancia/staff/cameras/{camera_id}/live-view/", headers=ADMIN
    )
    assert r.status_code == 200
    assert r.json()["granted"] is False

    # heartbeat → online → granted
    await citizen.post(
        "/vigilancia/edge/heartbeat/",
        json={"firmware_ver": "1.0.0"},
        headers=headers,
    )
    # asignar agent a la cámara directamente (cam no lo tenía)
    from app.domains.vigilancia.models import Camera

    cam = await db.get(Camera, camera_id)
    cam.agent_id = agent_id
    await db.commit()

    r = await citizen.post(
        f"/vigilancia/staff/cameras/{camera_id}/live-view/", headers=ADMIN
    )
    assert r.status_code == 200
    assert r.json()["granted"] is True
    assert r.json()["agent_id"] == agent_id

    # audit_log registra ambos intentos
    logs = await citizen.get("/vigilancia/staff/audit-log/", headers=ADMIN)
    actions = [log["action"] for log in logs.json()]
    assert actions.count("live_view") == 2


async def test_staff_cameras_lists_all_sites(citizen, client) -> None:
    """Staff ve cámaras de cualquier sitio (fix: el endpoint ciudadano
    filtraba por owner → el mapa del operador quedaba vacío)."""
    await _site_agent_camera(citizen)
    r = await client.get("/vigilancia/staff/cameras/", headers=ADMIN)
    assert r.status_code == 200
    rows = r.json()
    assert len(rows) == 1
    assert rows[0]["name"] == "Cam tienda"
    assert rows[0]["district_code"] == "150106"


async def test_heartbeat_sets_camera_last_ping(citizen, client) -> None:
    """El heartbeat marca last_ping en caps de cada cámara del sitio
    (campo que consume la app móvil — antes nadie lo escribía)."""
    camera_id, _, headers = await _site_agent_camera(citizen)
    r = await client.post("/vigilancia/edge/heartbeat/", headers=headers, json={})
    assert r.status_code == 200
    r = await citizen.get(f"/vigilancia/cameras/{camera_id}/")
    assert r.json()["last_ping"] is not None


async def test_heartbeat_keeps_removed_and_inactive(citizen, client, db) -> None:
    """Un ping 'ok' no puede revivir una cámara borrada (soft-delete) ni
    pausada por el usuario — son estados deliberados, no de liveness."""
    from app.domains.vigilancia.models import Camera

    camera_id, _, headers = await _site_agent_camera(citizen)
    for status in ("removed", "inactive"):
        cam = await db.get(Camera, camera_id)
        cam.status = status
        await db.commit()
        r = await client.post(
            "/vigilancia/edge/heartbeat/",
            headers=headers,
            json={"cameras_status": {str(camera_id): "ok"}},
        )
        assert r.status_code == 200
        await db.refresh(cam)
        assert cam.status == status
        assert "last_ping" not in (cam.caps or {})


async def test_edge_config_excludes_removed_and_inactive(citizen, client, db) -> None:
    """El edge no debe recibir config de cámaras borradas ni pausadas —
    antes solo se filtraba 'inactive' y las 'removed' seguían vivas."""
    from app.domains.vigilancia.models import Camera

    camera_id, _, headers = await _site_agent_camera(citizen)
    for status in ("removed", "inactive"):
        cam = await db.get(Camera, camera_id)
        cam.status = status
        await db.commit()
        r = await client.get("/vigilancia/edge/config/", headers=headers)
        assert r.status_code == 200
        assert r.json()["cameras"] == []
        cam.status = "active"
        await db.commit()


async def test_live_frame_rejects_removed_camera(citizen, client, db) -> None:
    """Ingest operativo: una cámara borrada no puede seguir subiendo
    frames (su evidencia histórica sigue legible, eso sí)."""
    import base64

    from app.domains.vigilancia.models import Camera

    camera_id, _, headers = await _site_agent_camera(citizen)
    cam = await db.get(Camera, camera_id)
    cam.status = "removed"
    await db.commit()
    frame = base64.b64encode(b"\xff\xd8\xff\xd9").decode()
    r = await client.post(
        "/vigilancia/edge/live-frame/",
        headers=headers,
        json={"camera_id": camera_id, "frame_b64": frame},
    )
    assert r.status_code == 409


async def test_upload_clip_links_to_event(citizen, client, db) -> None:
    """T09: el edge sube un clip mp4 y queda ligado al evento."""
    import base64

    camera_id, _, headers = await _site_agent_camera(citizen)
    # evento para enlazar
    r = await client.post(
        "/vigilancia/ingest/events/",
        headers=headers,
        json={
            "events": [
                {
                    "camera_id": camera_id,
                    "ts": "2026-10-15T20:00:00+00:00",
                    "source": "ivs",
                }
            ]
        },
    )
    assert r.status_code == 200
    clip = base64.b64encode(b"fake-mp4-bytes" * 100).decode()
    r = await client.post(
        "/vigilancia/edge/clips/",
        headers=headers,
        json={
            "camera_id": camera_id,
            "ts": "2026-10-15T20:00:05+00:00",
            "clip_b64": clip,
        },
    )
    assert r.status_code == 200
    assert r.json()["clip_key"].startswith("clips/")

    # Fallback (cam,ts): sin event_id el clip enlaza al evento
    # cercano sin clip — el edge sube el clip antes de flushear el
    # evento y no conoce su id de DB todavía.
    from sqlalchemy import select

    from app.domains.vigilancia.models import Event

    ev = (
        await db.execute(select(Event).where(Event.camera_id == camera_id))
    ).scalar_one()
    assert ev.clip_key == r.json()["clip_key"]


async def test_clip_before_event_links_on_ingest(citizen, client, db) -> None:
    """El edge sube el clip ANTES de flushear el evento (buffer):
    queda en pending_clips y se enlaza cuando el evento ingresa."""
    import base64

    camera_id, _, headers = await _site_agent_camera(citizen)
    clip = base64.b64encode(b"mp4data" * 50).decode()
    r = await client.post(
        "/vigilancia/edge/clips/",
        headers=headers,
        json={
            "camera_id": camera_id,
            "ts": "2026-10-15T20:00:30+00:00",
            "clip_b64": clip,
        },
    )
    assert r.status_code == 200
    clip_key = r.json()["clip_key"]

    # el evento llega DESPUÉS con ts cercano → debe heredar clip_key
    r = await client.post(
        "/vigilancia/ingest/events/",
        headers=headers,
        json={
            "events": [
                {
                    "camera_id": camera_id,
                    "ts": "2026-10-15T20:00:28+00:00",
                    "source": "ivs",
                }
            ]
        },
    )
    assert r.status_code == 200
    from sqlalchemy import select

    from app.domains.vigilancia.models import Event, PendingClip

    ev = (
        await db.execute(select(Event).where(Event.camera_id == camera_id))
    ).scalar_one()
    assert ev.clip_key == clip_key
    assert (await db.execute(select(PendingClip))).scalars().all() == []


async def test_upload_clip_rejects_bad_b64(citizen, client) -> None:
    camera_id, _, headers = await _site_agent_camera(citizen)
    r = await client.post(
        "/vigilancia/edge/clips/",
        headers=headers,
        json={
            "camera_id": camera_id,
            "ts": "2026-10-15T20:00:05+00:00",
            "clip_b64": "!!bad!!",
        },
    )
    assert r.status_code == 400


async def test_compat_matrix_public(client) -> None:
    """T21: la matriz de compatibilidad es pública (onboarding)."""
    r = await client.get("/vigilancia/compat/")
    assert r.status_code == 200
    data = r.json()
    assert "hikvision" in data["brands"]
    r = await client.get("/vigilancia/compat/?brand=Dahua&model=IPC-HFW")
    assert r.status_code == 200
    assert r.json()["adapter"] == "dahua"
    r = await client.get("/vigilancia/compat/?brand=unknownbrand")
    assert r.json()["supported"] is False


async def test_ota_check(citizen, client) -> None:
    """T12: el agente consulta el manifiesto OTA con device-key."""
    _, _, headers = await _site_agent_camera(citizen)
    r = await client.get("/vigilancia/edge/ota/?current=1.0.0", headers=headers)
    assert r.status_code == 200
    assert r.json()["latest"] == "1.0.0"
    assert r.json()["update_available"] is False


async def test_ota_windows_requires_manual_upgrade_before_145(
    citizen, client, monkeypatch
):
    from app.domains.vigilancia import edge

    async def manifest():
        return {
            "version": "1.4.6",
            "url": "https://pkg.test/amasuia-edge-1.4.6-windows.zip",
            "sha256": "ab" * 32,
            "mandatory": True,
            "signature": "ef" * 64,
        }

    monkeypatch.setattr(edge, "_load_ota_manifest", manifest)
    _, _, headers = await _site_agent_camera(citizen)
    for current in ("1.4.1", "1.4.4", "unknown"):
        response = await client.get(
            "/vigilancia/edge/ota/", params={"current": current}, headers=headers
        )
        assert response.status_code == 200
        assert response.json()["update_available"] is False
        assert response.json()["manual_update_required"] is True
    for current, expected in (("1.4.5", True), ("1.4.6", False), ("1.4.7", False)):
        response = await client.get(
            "/vigilancia/edge/ota/", params={"current": current}, headers=headers
        )
        assert response.status_code == 200
        assert response.json()["update_available"] is expected
        assert response.json()["signature"] == "ef" * 64


async def test_ota_check_manifiesto_firmado(
    citizen, client, tmp_path, monkeypatch
) -> None:
    """OTA firmado: si `ota/manifest.yaml`+`.sig` existen en storage,
    el endpoint los sirve con `signature`; firma mala → fallback env."""
    import yaml
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
    )

    from app.config import settings
    from app.core import models_registry

    _, _, headers = await _site_agent_camera(citizen)
    sk = Ed25519PrivateKey.generate()
    pub = sk.public_key().public_bytes_raw().hex()
    monkeypatch.setattr(settings, "models_pubkey", pub)
    monkeypatch.setattr(settings, "evidence_storage_dir", str(tmp_path))
    models_registry._manifest_cache = None

    doc = {
        "version": "2.0.0",
        "url": "https://pkg.test/agent-2.0.0.pkg",
        "sha256": "ab" * 32,
        "mandatory": True,
    }
    canonical = "|".join(
        str(doc[k]) for k in ("version", "url", "sha256", "mandatory")
    ).encode()
    sig = sk.sign(canonical).hex()
    raw = yaml.safe_dump(doc).encode()
    ota_dir = tmp_path / "ota"
    ota_dir.mkdir()
    (ota_dir / "manifest.yaml").write_bytes(raw)
    (ota_dir / "manifest.yaml.sig").write_text(sig)

    r = await client.get("/vigilancia/edge/ota/?current=1.0.0", headers=headers)
    assert r.status_code == 200
    j = r.json()
    assert j["latest"] == "2.0.0"
    assert j["mandatory"] is True
    assert j["signature"] == sig
    assert j["update_available"] is True

    # Firma adulterada → no se sirve el manifiesto (fallback env).
    (ota_dir / "manifest.yaml.sig").write_text("00" * 64)
    r = await client.get("/vigilancia/edge/ota/?current=1.0.0", headers=headers)
    j = r.json()
    assert "signature" not in j
    assert j["latest"] == settings.ota_version


async def test_ota_manifiesto_sin_firma_rechazado_con_pubkey(
    citizen, client, tmp_path, monkeypatch
) -> None:
    """Fail-closed: con MODELS_PUBKEY configurada un manifest.yaml sin
    .sig no se sirve (fallback env); sin pubkey sí — compat dev."""
    import yaml
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
    )

    from app.config import settings
    from app.core import models_registry

    _, _, headers = await _site_agent_camera(citizen)
    pub = Ed25519PrivateKey.generate().public_key().public_bytes_raw().hex()
    monkeypatch.setattr(settings, "evidence_storage_dir", str(tmp_path))
    models_registry._manifest_cache = None

    doc = {
        "version": "2.0.0",
        "url": "https://pkg.test/agent-2.0.0.pkg",
        "sha256": "ab" * 32,
        "mandatory": False,
    }
    ota_dir = tmp_path / "ota"
    ota_dir.mkdir()
    (ota_dir / "manifest.yaml").write_bytes(yaml.safe_dump(doc).encode())
    # Sin .sig + pubkey configurada → no se sirve.
    monkeypatch.setattr(settings, "models_pubkey", pub)
    r = await client.get("/vigilancia/edge/ota/?current=1.0.0", headers=headers)
    j = r.json()
    assert "signature" not in j
    assert j["latest"] == settings.ota_version
    # Sin pubkey (dev) el manifiesto sin firma sí se sirve.
    monkeypatch.setattr(settings, "models_pubkey", "")
    r = await client.get("/vigilancia/edge/ota/?current=1.0.0", headers=headers)
    j = r.json()
    assert j["latest"] == "2.0.0"
    assert j["signature"] is None


async def test_camera_snapshot_404_without_evidence(citizen, client) -> None:
    """T23 parcial: snapshot preview auditado; 404 si no hay evidencia."""
    camera_id, _, _ = await _site_agent_camera(citizen)
    r = await client.get(
        f"/vigilancia/staff/cameras/{camera_id}/snapshot/", headers=ADMIN
    )
    assert r.status_code == 404
    # el intento quedó auditado
    r = await client.get("/vigilancia/staff/audit-log/", headers=ADMIN)
    assert any(a["action"] == "live_view_snapshot" for a in r.json())


async def test_municipal_feed_requires_double_optin(citizen, db):
    """N6: revocar consentimiento excluye el sitio del feed aunque hubiera
    convenio; municipal_opt_in_at=None = sin consentimiento explícito."""
    camera_id, _, headers = await _site_agent_camera(citizen)
    await citizen.post(
        "/vigilancia/staff/agreements/",
        json={
            "district_code": "150106",
            "municipality_name": "Muni SJL",
            "legal_basis": "ley30120",
        },
        headers=ADMIN,
    )
    ev = {
        "camera_id": camera_id,
        "ts": datetime.now(UTC).isoformat(),
        "source": "ivs",
        "signature_sha256": "c3" * 32,
    }
    await citizen.post(
        "/vigilancia/ingest/events/", json={"events": [ev]}, headers=headers
    )
    url = "/vigilancia/staff/municipal/feed/?district_code=150106"
    assert len((await citizen.get(url, headers=ADMIN)).json()["incidents"]) == 1

    # El propietario revoca el consentimiento → el sitio sale del feed.
    sites = await citizen.get("/vigilancia/sites/")
    site_id = sites.json()[0]["id"]
    r = await citizen.post(
        f"/vigilancia/sites/{site_id}/municipal-consent/", json={"consent": False}
    )
    assert r.status_code == 200
    assert r.json()["municipal_opt_in_at"] is None
    assert len((await citizen.get(url, headers=ADMIN)).json()["incidents"]) == 0

    # Re-consentir lo devuelve al feed con nuevo timestamp.
    r = await citizen.post(
        f"/vigilancia/sites/{site_id}/municipal-consent/", json={"consent": True}
    )
    assert r.json()["municipal_opt_in_at"] is not None
    assert len((await citizen.get(url, headers=ADMIN)).json()["incidents"]) == 1


async def test_municipal_agreement_idempotent_and_feed_resilient(citizen, db):
    """Regresión prod: dos convenios activos para el mismo distrito
    hacían scalar_one_or_none() explotar (MultipleResultsFound → 500).
    create es idempotente y el feed toma el más reciente."""
    from app.domains.vigilancia.models import MunicipalAgreement

    camera_id, _, headers = await _site_agent_camera(citizen)
    body = {
        "district_code": "150106",
        "municipality_name": "Muni SJL",
        "legal_basis": "ley30120",
    }
    r1 = await citizen.post("/vigilancia/staff/agreements/", json=body, headers=ADMIN)
    assert r1.status_code == 200
    r2 = await citizen.post("/vigilancia/staff/agreements/", json=body, headers=ADMIN)
    assert r2.status_code == 200
    assert r2.json()["already"] is True
    assert r2.json()["id"] == r1.json()["id"]

    # Duplicado legado en BD (pre-fix) → el feed no debe 500.
    ag = MunicipalAgreement(
        district_code="150106",
        municipality_name="Muni Dup",
        scope={"feeds": ["eventos_federados", "stats"]},
        status="active",
    )
    db.add(ag)
    await db.commit()
    ev = {
        "camera_id": camera_id,
        "ts": datetime.now(UTC).isoformat(),
        "source": "ivs",
        "signature_sha256": "d4" * 32,
    }
    await citizen.post(
        "/vigilancia/ingest/events/", json={"events": [ev]}, headers=headers
    )
    url = "/vigilancia/staff/municipal/feed/?district_code=150106"
    r = await citizen.get(url, headers=ADMIN)
    assert r.status_code == 200
    assert r.json()["agreement_id"] == ag.id  # el más reciente


# ---------------- jurisdicción por BD (staff_districts) ------------------


async def test_staff_districts_merge_into_scope(citizen, db, monkeypatch):
    """El JWT de identity no emite `districts` — las filas de
    staff_districts se unen al scope del policía (fail-closed sin ellas)."""
    import types

    import app.core.auth as auth
    from app.domains.vigilancia.models import StaffDistrict

    db.add(
        StaffDistrict(
            user_sub="police-uuid-1", district_code="150137", granted_by="admin"
        )
    )
    await db.commit()

    monkeypatch.setattr(
        auth,
        "staff_claims",
        lambda req: {"sub": "police-uuid-1", "roles": ["police"]},
    )
    req = types.SimpleNamespace(headers={})
    scope, roles = await auth._resolve_scope(req, db)
    assert scope.districts == frozenset({"150137"})
    assert "police" in roles

    # Claim del JWT + fila BD → unión (no reemplazo)
    monkeypatch.setattr(
        auth,
        "staff_claims",
        lambda req: {
            "sub": "police-uuid-1",
            "roles": ["police"],
            "districts": ["150101"],
        },
    )
    scope, _ = await auth._resolve_scope(req, db)
    assert scope.districts == frozenset({"150101", "150137"})

    # Sin fila en BD y sin claim → vacío (fail closed, como antes)
    monkeypatch.setattr(
        auth,
        "staff_claims",
        lambda req: {"sub": "police-sin-jurisdiccion", "roles": ["police"]},
    )
    scope, _ = await auth._resolve_scope(req, db)
    assert scope.districts == frozenset()


async def test_staff_scopes_admin_crud(client):
    """Solo plataforma/admin-key gestiona jurisdicciones; se audita."""
    from sqlalchemy import select

    from app.domains.vigilancia.models import AuditLog

    # Grant idempotente
    r = await client.post(
        "/vigilancia/staff/scopes/",
        json={"user_sub": "police-uuid-9", "district_code": "150137"},
        headers=ADMIN,
    )
    assert r.status_code == 201
    sid = r.json()["id"]
    r = await client.post(
        "/vigilancia/staff/scopes/",
        json={"user_sub": "police-uuid-9", "district_code": "150137"},
        headers=ADMIN,
    )
    assert r.status_code == 201 and r.json()["id"] == sid

    rows = (await client.get("/vigilancia/staff/scopes/", headers=ADMIN)).json()
    assert any(x["user_sub"] == "police-uuid-9" for x in rows)

    url = f"/vigilancia/staff/scopes/{sid}/"
    r = await client.delete(url, headers=ADMIN)
    assert r.status_code == 204
    assert (await client.delete(url, headers=ADMIN)).status_code == 404

    # Grant + revoke auditados
    from app.database import SessionLocal as async_session

    async with async_session() as db:
        actions = (
            (
                await db.execute(
                    select(AuditLog.action).where(
                        AuditLog.resource == "staff_districts",
                        AuditLog.resource_id == "police-uuid-9",
                    )
                )
            )
            .scalars()
            .all()
        )
    assert set(actions) == {"scope_grant", "scope_revoke"}


async def test_staff_scopes_restricted_denied(client):
    """Un scope restringido no puede gestionar jurisdicciones."""
    from app.core.auth import StaffScope, staff_scope
    from app.main import app

    app.dependency_overrides[staff_scope] = lambda: StaffScope(
        "police-x", frozenset({"150137"})
    )
    try:
        r = await client.post(
            "/vigilancia/staff/scopes/",
            json={"user_sub": "otro-user", "district_code": "150101"},
        )
        assert r.status_code == 403
        assert (await client.get("/vigilancia/staff/scopes/")).status_code == 403
    finally:
        app.dependency_overrides.pop(staff_scope, None)


async def test_upload_clip_idempotent_on_retry(citizen, client, db) -> None:
    """El edge reintenta el upload cuando la respuesta se pierde
    (504 del proxy tras escribir). El segundo POST del mismo clip
    debe devolver la MISMA clip_key sin duplicar storage/pending."""
    import base64

    camera_id, _, headers = await _site_agent_camera(citizen)
    clip = base64.b64encode(b"mp4data" * 50).decode()
    payload = {
        "camera_id": camera_id,
        "ts": "2026-10-15T20:00:30+00:00",
        "clip_b64": clip,
    }
    r1 = await client.post("/vigilancia/edge/clips/", headers=headers, json=payload)
    r2 = await client.post("/vigilancia/edge/clips/", headers=headers, json=payload)
    assert r1.status_code == 200 and r2.status_code == 200
    assert r1.json()["clip_key"] == r2.json()["clip_key"]

    from sqlalchemy import select

    from app.domains.vigilancia.models import PendingClip

    pendings = (await db.execute(select(PendingClip))).scalars().all()
    assert len(pendings) == 1  # un solo pending, no duplicado


async def test_citizen_delete_incident_with_references(citizen, db):
    """Regresión prod (sim M6x): DELETE /incidents/{id}/ explotaba 500
    con IntegrityError cuando el incidente tenía Alert u otras FK —
    solo borraba incident_events. Ahora limpia hijos no-nulos y hace
    SET NULL en referencias de negocio."""
    from sqlalchemy import select

    from app.domains.vigilancia.models import Alert, Incident

    camera_id, _, headers = await _site_agent_camera(citizen)
    ev = {
        "camera_id": camera_id,
        "ts": datetime.now(UTC).isoformat(),
        "source": "ivs",
        "objects": [{"class": "person", "score": 0.9}],
        "signature_sha256": "e5" * 32,
    }
    await citizen.post(
        "/vigilancia/ingest/events/", json={"events": [ev]}, headers=headers
    )
    inc = (
        await db.execute(select(Incident).order_by(Incident.id.desc()).limit(1))
    ).scalar_one()
    # Referencia de negocio que antes rompía el delete (FK a incidents)
    alert = Alert(incident_id=inc.id, channel="push", recipient="+51999000111")
    db.add(alert)
    await db.commit()

    r = await citizen.delete(f"/vigilancia/incidents/{inc.id}/")
    assert r.status_code == 204
    await db.refresh(alert)
    assert alert.incident_id is None  # SET NULL, la alerta conserva historia
    gone = (
        await db.execute(select(Incident).where(Incident.id == inc.id))
    ).scalar_one_or_none()
    assert gone is None
    assert (await citizen.delete(f"/vigilancia/incidents/{inc.id}/")).status_code == 404


# ---------------- scope en endpoints de flota (bug sim M20) -------------


async def test_staff_fleet_endpoints_respect_scope(citizen, client, monkeypatch):
    """Regresión del hallazgo M20 prod: require_staff aceptaba
    cualquier JWT del producto → un ciudadano veía agents/fleet/usage/
    authorities/pipeline-metrics de toda la plataforma.

    Ahora: staff_scope + filtro por distrito — ciudadano (scope vacío)
    recibe [] o 403; autoridad ve solo su distrito; plataforma todo.
    """
    import app.core.auth as auth

    await _site_agent_camera(citizen)  # sitio district 150106 + agente

    # Ciudadano: JWT válido del producto, sin roles → scope vacío
    monkeypatch.setattr(
        auth,
        "staff_claims",
        lambda req: {"sub": "citizen-fleet-1", "products": ["amasuia"]},
    )
    for path, want in (
        ("/vigilancia/staff/agents/", 200),
        ("/vigilancia/staff/fleet/", 200),
        ("/vigilancia/staff/usage/", 200),
        ("/vigilancia/staff/authorities/", 403),
        ("/vigilancia/staff/pipeline-metrics/", 403),
    ):
        r = await client.get(path)
        assert r.status_code == want, f"{path} → {r.status_code}"
        if want == 200:
            assert r.json() == [], f"{path} devolvió datos a ciudadano"

    # Policía con distrito 150106 → ve el agente de ese distrito
    monkeypatch.setattr(
        auth,
        "staff_claims",
        lambda req: {
            "sub": "police-fleet-1",
            "roles": ["police"],
            "districts": ["150106"],
        },
    )
    r = await client.get("/vigilancia/staff/agents/")
    assert r.status_code == 200
    assert len(r.json()) >= 1

    # Policía de OTRO distrito → scope vacío → []
    monkeypatch.setattr(
        auth,
        "staff_claims",
        lambda req: {
            "sub": "police-fleet-2",
            "roles": ["police"],
            "districts": ["150101"],
        },
    )
    for path in (
        "/vigilancia/staff/agents/",
        "/vigilancia/staff/fleet/",
        "/vigilancia/staff/usage/",
    ):
        r = await client.get(path)
        assert r.status_code == 200 and r.json() == [], path
    r = await client.get("/vigilancia/staff/authorities/")
    assert r.status_code == 403
