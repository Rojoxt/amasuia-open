"""Tests del dominio vigilancia: registro, ingest, correlación, audio."""

import base64
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

ADMIN = {"X-Admin-API-Key": "dev-admin-key-amasuia-local-32chars"}
INGEST = "dev-ingest-key-amasuia-local-32ch"

_SNAPSHOT_B64 = base64.b64encode(b"\xff\xd8\xff\xe0fake-jpeg").decode()


async def _site_and_camera(citizen) -> tuple[int, int, dict]:
    """Crea sitio + agente + cámara; devuelve (camera_id, agent_id, headers)."""
    r = await citizen.post(
        "/vigilancia/sites/",
        json={"name": "Casa test", "type": "home", "lat": -12.05, "lon": -77.04},
    )
    assert r.status_code == 200, r.text
    site_id = r.json()["id"]

    r = await citizen.post(
        f"/vigilancia/agents/register/?site_id={site_id}",
        json={"kind": "box", "model": "RK3568"},
    )
    assert r.status_code == 200, r.text
    agent_id, device_key = r.json()["agent_id"], r.json()["device_key"]

    r = await citizen.post(
        f"/vigilancia/cameras/?site_id={site_id}",
        json={"name": "Cam entrada", "brand": "hikvision", "has_audio": True},
    )
    assert r.status_code == 200, r.text
    camera_id = r.json()["id"]

    headers = {"X-Ingest-Key": INGEST, "X-Device-Key": device_key}
    return camera_id, agent_id, headers


async def test_register_site_camera_agent(citizen):
    camera_id, agent_id, _ = await _site_and_camera(citizen)
    assert camera_id > 0 and agent_id > 0

    r = await citizen.get("/vigilancia/cameras/")
    assert r.status_code == 200
    cams = r.json()
    assert len(cams) == 1
    assert cams[0]["has_audio"] is True


async def test_register_camera_assist_reports_default_on(citizen):
    # Issue #206: la ayuda vecinal nace ACTIVA por defecto — el owner
    # puede apagarla por cámara o masivamente desde Configuración,
    # pero el alta no exige opt-in manual cámara por cámara.
    camera_id, _, _ = await _site_and_camera(citizen)
    r = await citizen.get(f"/vigilancia/cameras/{camera_id}/")
    assert r.status_code == 200, r.text
    assert r.json()["assist_reports"] is True


async def test_register_camera_assist_reports_opt_out(citizen):
    camera_id, _, _ = await _site_and_camera(citizen)
    r = await citizen.patch(
        f"/vigilancia/cameras/{camera_id}/", json={"assist_reports": False}
    )
    assert r.status_code == 200, r.text
    assert r.json()["assist_reports"] is False


async def test_cameras_no_auth(client):

    r = await client.get("/vigilancia/cameras/")
    assert r.status_code == 401


async def test_ingest_event_creates_incident(citizen):
    camera_id, _, headers = await _site_and_camera(citizen)
    ev = {
        "camera_id": camera_id,
        "ts": datetime.now(UTC).isoformat(),
        "source": "ivs",
        "objects": [{"class": "person", "score": 0.92}],
        "snapshot_b64": _SNAPSHOT_B64,
        "signature_sha256": "a" * 64,
    }
    r = await citizen.post(
        "/vigilancia/ingest/events/", json={"events": [ev]}, headers=headers
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["accepted"] == 1 and body["incidents_created"] == 1

    r = await citizen.get("/vigilancia/incidents/", headers=ADMIN)
    assert r.status_code == 200
    assert len(r.json()) == 1
    assert r.json()[0]["kind"] == "intrusion"


async def test_ingest_dedup_idempotent(citizen):
    camera_id, _, headers = await _site_and_camera(citizen)
    ev = {
        "camera_id": camera_id,
        "ts": "2026-10-14T20:00:00+00:00",
        "source": "motion",
        "signature_sha256": "b" * 64,
    }
    for _ in range(2):
        r = await citizen.post(
            "/vigilancia/ingest/events/", json={"events": [ev]}, headers=headers
        )
        assert r.status_code == 200
    # mismo (camera, ts, signature) → segundo lote deduplicado
    assert r.json()["deduped"] == 1


async def test_ingest_correlates_to_open_incident(citizen):
    """Dos eventos del mismo sitio en <5min → un solo incidente."""
    camera_id, _, headers = await _site_and_camera(citizen)
    """Dos eventos del mismo sitio en <5min → un solo incidente."""
    for i in range(2):
        ev = {
            "camera_id": camera_id,
            "ts": datetime.now(UTC).isoformat(),
            "source": "ivs",
            "objects": [{"class": "person", "score": 0.9}],
            "signature_sha256": f"{'c' * 63}{i}",
        }
        r = await citizen.post(
            "/vigilancia/ingest/events/", json={"events": [ev]}, headers=headers
        )
        assert r.status_code == 200
    r = await citizen.get("/vigilancia/incidents/", headers=ADMIN)
    assert len(r.json()) == 1


async def test_ingest_rejects_bad_device_key(citizen):
    camera_id, _, _ = await _site_and_camera(citizen)
    ev = {
        "camera_id": camera_id,
        "ts": datetime.now(UTC).isoformat(),
        "source": "ivs",
    }
    r = await citizen.post(
        "/vigilancia/ingest/events/",
        json={"events": [ev]},
        headers={"X-Ingest-Key": INGEST, "X-Device-Key": "wrong"},
    )
    assert r.status_code == 401


async def test_ingest_rejects_no_ingest_key(citizen, db):
    from app.core.device_auth import hash_device_key
    from app.domains.vigilancia.models import Agent, Site

    site = Site(name="S", type="home", owner_user_id="x")
    db.add(site)
    await db.flush()
    agent = Agent(
        site_id=site.id,
        device_key_hash=hash_device_key("k"),
    )
    db.add(agent)
    await db.commit()
    r = await citizen.post(
        "/vigilancia/ingest/events/",
        json={
            "events": [
                {"camera_id": 1, "ts": datetime.now(UTC).isoformat(), "source": "ivs"}
            ]
        },
        headers={"X-Device-Key": "k"},
    )
    assert r.status_code == 401


async def test_audio_fused_elevates_severity(citizen):
    """Fusión audio+video → severidad 'high' → cola de verificación."""
    camera_id, _, headers = await _site_and_camera(citizen)
    ev = {
        "camera_id": camera_id,
        "ts": datetime.now(UTC).isoformat(),
        "source": "audio_fused",
        "objects": [{"class": "person", "score": 0.8}],
        "audio_hits": [{"class": "gunshot", "score": 0.87}],
        "signature_sha256": "d" * 64,
    }
    r = await citizen.post(
        "/vigilancia/ingest/events/", json={"events": [ev]}, headers=headers
    )
    assert r.status_code == 200
    r = await citizen.get("/vigilancia/incidents/", headers=ADMIN)
    assert r.json()[0]["severity"] == "high"
    assert r.json()[0]["kind"] == "gunshot"


async def test_dashboard_stats_and_resolve(citizen):
    camera_id, _, headers = await _site_and_camera(citizen)
    r = await citizen.get("/vigilancia/dashboard/stats/", headers=ADMIN)
    assert r.status_code == 200
    stats = r.json()
    assert stats["active_cameras"] == 1
    ev = {
        "camera_id": camera_id,
        "ts": datetime.now(UTC).isoformat(),
        "source": "ivs",
        "signature_sha256": "e" * 64,
    }
    r = await citizen.post(
        "/vigilancia/ingest/events/", json={"events": [ev]}, headers=headers
    )
    assert r.json()["incidents_created"] == 1

    inc_id = (await citizen.get("/vigilancia/incidents/", headers=ADMIN)).json()[0][
        "id"
    ]
    r = await citizen.post(
        f"/vigilancia/incidents/{inc_id}/resolve/",
        json={"resolution": "resolved"},
        headers=ADMIN,
    )
    assert r.status_code == 200
    assert r.json()["status"] == "resolved"

    # staff-only sin credenciales → 401
    r = await citizen.post(
        f"/vigilancia/incidents/{inc_id}/resolve/",
        json={"resolution": "resolved"},
    )
    assert r.status_code == 401


async def test_my_alerts_and_acknowledge(citizen, db):
    """Alertas del ciudadano: lista solo las suyas y puede acusarlas."""
    from app.domains.vigilancia.models import Alert, Incident

    camera_id, _, _ = await _site_and_camera(citizen)
    # Incident manual sobre el sitio del citizen (owner="citizen-test-1")
    from app.domains.vigilancia.models import Camera

    cam = await db.get(Camera, camera_id)
    inc = Incident(site_id=cam.site_id, kind="intrusion", severity="med", status="open")
    db.add(inc)
    await db.flush()
    alert = Alert(
        incident_id=inc.id,
        channel="whatsapp",
        recipient="+51999000111",
        payload={"kind": "intrusion"},
        status="sent",
    )
    db.add(alert)
    await db.commit()

    r = await citizen.get("/vigilancia/alerts/my-alerts/")
    assert r.status_code == 200
    items = r.json()
    assert len(items) == 1
    assert items[0]["status"] == "sent"

    r = await citizen.post(f"/vigilancia/alerts/{alert.id}/acknowledge/")
    assert r.status_code == 200
    assert r.json()["status"] == "acked"


async def test_acknowledge_user_targeted_alert_without_incident(citizen, db):
    """Una alerta directa sin incidente puede acusarse por su usuario destino."""
    from app.domains.vigilancia.models import Alert

    alert = Alert(
        incident_id=None,
        channel="push",
        recipient="citizen-test-1",
        payload={"type": "retro_consent", "user_id": "citizen-test-1"},
        status="sent",
    )
    db.add(alert)
    await db.commit()

    r = await citizen.get("/vigilancia/alerts/my-alerts/")
    assert r.status_code == 200
    assert alert.id in {row["id"] for row in r.json()}

    r = await citizen.post(f"/vigilancia/alerts/{alert.id}/acknowledge/")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "acked"


async def test_acknowledge_orphan_alert_by_payload_site_owner(citizen, db):
    """Watchdog/digest sin incidente se acusa por el sitio del payload."""
    from app.domains.vigilancia.models import Alert, Camera

    camera_id, _, _ = await _site_and_camera(citizen)
    cam = await db.get(Camera, camera_id)
    alert = Alert(
        incident_id=None,
        channel="whatsapp",
        recipient="+51999000111",
        payload={"type": "edge_offline", "site_id": cam.site_id},
        status="sent",
    )
    db.add(alert)
    await db.commit()

    r = await citizen.post(f"/vigilancia/alerts/{alert.id}/acknowledge/")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "acked"


async def test_acknowledge_user_targeted_alert_rejects_other_user(citizen, db):
    """El criterio user_id no abre ack de alertas dirigidas a otro usuario."""
    from app.domains.vigilancia.models import Alert

    alert = Alert(
        incident_id=None,
        channel="push",
        recipient="other-user",
        payload={"type": "retro_consent", "user_id": "other-user"},
        status="sent",
    )
    db.add(alert)
    await db.commit()

    r = await citizen.post(f"/vigilancia/alerts/{alert.id}/acknowledge/")
    assert r.status_code == 403


async def test_incident_tracking_empty(citizen):
    """Tracking de incidente sin sesiones → sessions vacías (no error)."""
    camera_id, _, headers = await _site_and_camera(citizen)
    ev = {
        "camera_id": camera_id,
        "ts": datetime.now(UTC).isoformat(),
        "source": "ivs",
        "signature_sha256": "f" * 64,
    }
    await citizen.post(
        "/vigilancia/ingest/events/", json={"events": [ev]}, headers=headers
    )
    inc_id = (await citizen.get("/vigilancia/incidents/", headers=ADMIN)).json()[0][
        "id"
    ]
    r = await citizen.get(f"/vigilancia/incidents/{inc_id}/tracking/", headers=ADMIN)
    assert r.status_code == 200
    assert r.json() == {"incident_id": inc_id, "sessions": []}


async def test_test_connection_private_and_invalid(citizen):
    """URL privada → reachable None (la prueba real la hace el edge);
    esquema inválido → rechazo explícito."""
    r = await citizen.post(
        "/vigilancia/cameras/test-connection/",
        json={"stream_url": "rtsp://admin:pass@192.168.1.10:554/Streaming/1"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["reachable"] is None
    assert body["host"] == "192.168.1.10" and body["port"] == 554

    r = await citizen.post(
        "/vigilancia/cameras/test-connection/",
        json={"stream_url": "ftp://algo"},
    )
    assert r.json()["reachable"] is False


async def test_dashboard_stats_metrics(citizen):
    """avg_response_time y success_rate se calculan de cierres del día."""
    camera_id, _, headers = await _site_and_camera(citizen)
    ev = {
        "camera_id": camera_id,
        "ts": datetime.now(UTC).isoformat(),
        "source": "ivs",
        "signature_sha256": "d4" * 32,
    }
    await citizen.post(
        "/vigilancia/ingest/events/", json={"events": [ev]}, headers=headers
    )
    inc = (await citizen.get("/vigilancia/incidents/active/", headers=ADMIN)).json()
    inc_id = inc[0]["id"] if isinstance(inc, list) else inc["items"][0]["id"]
    r = await citizen.post(
        f"/vigilancia/incidents/{inc_id}/resolve/",
        json={"resolution": "resolved", "note": "ok"},
        headers=ADMIN,
    )
    assert r.status_code == 200
    stats = (await citizen.get("/vigilancia/dashboard/stats/", headers=ADMIN)).json()
    assert stats["avg_response_time"] is not None
    assert stats["avg_response_time"] >= 0
    assert stats["success_rate"] == 100.0


async def test_evidence_ledger_verify(citizen, db):
    """T33: firma Ed25519 del edge + hash-chain por sitio + verify.

    Cubre: evento firmado → verify OK; evento adulterado →
    content_integrity False y la cadena se rompe.
    """
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
    )
    from sqlalchemy import select

    from app.domains.vigilancia import evidence
    from app.domains.vigilancia.models import Event

    camera_id, _, headers = await _site_and_camera(citizen)

    # El edge genera su par Ed25519 y lo anuncia por heartbeat (caps)
    priv = Ed25519PrivateKey.generate()
    pub_hex = (
        priv.public_key()
        .public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        .hex()
    )
    r = await citizen.post(
        "/vigilancia/edge/heartbeat/",
        json={"caps": {"evidence_pubkey": pub_hex}},
        headers=headers,
    )
    assert r.status_code == 200, r.text

    # Firma del evento exactamente como lo hace agent/signer.py
    ts_iso = datetime.now(UTC).isoformat()
    objects = [{"class": "person", "score": 0.9}]
    snap_sha = evidence.snapshot_sha(_SNAPSHOT_B64)
    canon = evidence.canonical_content(camera_id, ts_iso, "ivs", objects, snap_sha)
    import hashlib

    content_hash = hashlib.sha256(canon.encode()).hexdigest()
    sig = priv.sign(content_hash.encode()).hex()

    ev = {
        "camera_id": camera_id,
        "ts": ts_iso,
        "source": "ivs",
        "objects": objects,
        "snapshot_b64": _SNAPSHOT_B64,
        "signature_sha256": content_hash,
        "signature_ed25519": sig,
    }
    r = await citizen.post(
        "/vigilancia/ingest/events/", json={"events": [ev]}, headers=headers
    )
    assert r.status_code == 200, r.text

    event_id = (
        (await db.execute(select(Event.id).order_by(Event.id.desc()).limit(1)))
        .scalars()
        .first()
    )
    r = await citizen.get(f"/vigilancia/evidence/verify/{event_id}", headers=ADMIN)
    assert r.status_code == 200, r.text
    v = r.json()
    assert v["signature_valid"] is True
    assert v["content_integrity"] is True
    assert v["chain_ok"] is True
    assert v["tamper_evident"] is True

    # Adulteración: modificar el evento en la tabla rompe la prueba
    event = await db.get(Event, event_id)
    event.objects = [{"class": "car", "score": 0.1}]
    await db.commit()
    r = await citizen.get(f"/vigilancia/evidence/verify/{event_id}", headers=ADMIN)
    v2 = r.json()
    assert v2["content_integrity"] is False
    assert v2["chain_ok"] is False
    assert v2["tamper_evident"] is False


async def test_evidence_verify_requires_staff(citizen):
    r = await citizen.get("/vigilancia/evidence/verify/1")
    assert r.status_code in (401, 403)


async def test_contact_public_endpoint(citizen):
    """Formulario de la landing: público, persiste, lista para staff."""
    r = await citizen.post(
        "/vigilancia/contact/",
        json={
            "nombre": "Vecina Prueba",
            "email": "vecina@example.com",
            "telefono": "999888777",
            "organizacion": "Junta vecinal",
            "mensaje": "Quiero registrar mis cámaras",
        },
    )
    assert r.status_code == 201, r.text
    leads = (await citizen.get("/vigilancia/contact/", headers=ADMIN)).json()
    assert any(lead["email"] == "vecina@example.com" for lead in leads)


async def test_site_rename_owner_only(citizen, client):
    """PATCH /sites/{id}/ renombra el sitio del owner; 404 en ajeno."""
    r = await citizen.post(
        "/vigilancia/sites/",
        json={"name": "Casa vieja", "type": "home", "lat": -12.05, "lon": -77.04},
    )
    site_id = r.json()["id"]

    r = await citizen.patch(
        f"/vigilancia/sites/{site_id}/", json={"name": "Casa nueva"}
    )
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "Casa nueva"

    sites = (await citizen.get("/vigilancia/sites/")).json()
    assert sites[0]["name"] == "Casa nueva"

    # sitio ajeno → 404 (el client anónimo ni siquiera pasa auth)
    r = await citizen.patch("/vigilancia/sites/999999/", json={"name": "X casa"})
    assert r.status_code == 404

    # nombre inválido → 422
    r = await citizen.patch(f"/vigilancia/sites/{site_id}/", json={"name": "ab"})
    assert r.status_code == 422


async def test_incidents_filtros_y_facetas(citizen, db):
    """Panel policial a escala: filtros server-side por severidad,
    distrito y texto + facetas agregadas para la barra de filtros."""
    from app.domains.vigilancia.models import Camera, Incident, Site

    camera_id, _, _ = await _site_and_camera(citizen)
    cam = await db.get(Camera, camera_id)
    site = await db.get(Site, cam.site_id)
    site.district_code = "150101"  # Lima Cercado
    site.name = "Bodega Central"
    db.add_all(
        [
            Incident(
                site_id=site.id,
                district_code=site.district_code,
                kind="intrusion",
                severity="high",
                status="open",
            ),
            Incident(
                site_id=site.id,
                district_code=site.district_code,
                kind="loitering",
                severity="low",
                status="tracking",
            ),
            Incident(
                site_id=site.id,
                district_code=site.district_code,
                kind="intrusion",
                severity="high",
                status="resolved",
            ),
        ]
    )
    await db.commit()

    # /incidents/active/ con filtro severidad
    r = await citizen.get("/vigilancia/incidents/active/?severity=high", headers=ADMIN)
    assert r.status_code == 200, r.text
    rows = r.json()
    assert len(rows) == 1 and rows[0]["severity"] == "high"
    assert rows[0]["site_name"] == "Bodega Central"
    assert rows[0]["district_code"] == "150101"

    # filtro por distrito
    r = await citizen.get(
        "/vigilancia/incidents/active/?district=150101", headers=ADMIN
    )
    assert len(r.json()) == 2
    r = await citizen.get(
        "/vigilancia/incidents/active/?district=150139", headers=ADMIN
    )
    assert len(r.json()) == 0

    # búsqueda por nombre de sitio
    r = await citizen.get("/vigilancia/incidents/active/?q=bodega", headers=ADMIN)
    assert len(r.json()) == 2

    # /incidents/ incluye resueltos y respeta status
    r = await citizen.get("/vigilancia/incidents/?status=resolved", headers=ADMIN)
    assert len(r.json()) == 1

    # facetas: agregados para selects/chips del panel
    r = await citizen.get("/vigilancia/incidents/facets/", headers=ADMIN)
    assert r.status_code == 200, r.text
    f = r.json()
    districts = {d["district_code"]: d["count"] for d in f["districts"]}
    assert districts["150101"] == 2
    sevs = {s["severity"]: s["count"] for s in f["severities"]}
    assert sevs["high"] == 1 and sevs["low"] == 1
    statuses = {s["status"]: s["count"] for s in f["statuses"]}
    assert statuses["resolved"] == 1


async def test_incident_prioridad_distrito_sla(citizen, db):
    """Modelo a escala municipal: el incidente nace con district_code
    denormalizado del sitio, priority_score y sla_due_at."""
    from app.domains.vigilancia.models import Incident, Site

    camera_id, _, headers = await _site_and_camera(citizen)
    from app.domains.vigilancia.models import Camera

    cam = await db.get(Camera, camera_id)
    site = await db.get(Site, cam.site_id)
    site.district_code = "150104"  # Breña
    await db.commit()

    ev = {
        "camera_id": camera_id,
        "ts": datetime.now(UTC).isoformat(),
        "source": "ivs",
        "objects": [{"class": "person", "score": 0.92}],
        "snapshot_b64": _SNAPSHOT_B64,
        "signature_sha256": "c" * 64,
    }
    r = await citizen.post(
        "/vigilancia/ingest/events/", json={"events": [ev]}, headers=headers
    )
    assert r.status_code == 200, r.text
    inc = (await db.execute(select(Incident))).scalar_one()
    assert inc.district_code == "150104"
    assert inc.priority_score and inc.priority_score > 0
    assert inc.sla_due_at is not None

    # /incidents/active/ ordena por prioridad y expone los campos
    r = await citizen.get("/vigilancia/incidents/active/", headers=ADMIN)
    row = r.json()[0]
    assert row["priority_score"] == inc.priority_score
    assert row["district_code"] == "150104"
    assert row["sla_due_at"] is not None


async def test_resolve_fp_etiqueta_eventos(citizen, db):
    """Resolver como falso positivo marca incident_events.is_fp —
    etiquetas gratis para el dataset de evaluación (T66)."""
    from app.domains.vigilancia.models import Event, Incident, IncidentEvent

    camera_id, _, _ = await _site_and_camera(citizen)
    from app.domains.vigilancia.models import Camera

    cam = await db.get(Camera, camera_id)
    ev = Event(
        camera_id=camera_id,
        site_id=cam.site_id,
        ts=datetime.now(UTC),
        source="ivs",
    )
    inc = Incident(site_id=cam.site_id, kind="intrusion", severity="high")
    db.add_all([ev, inc])
    await db.flush()
    db.add(IncidentEvent(incident_id=inc.id, event_id=ev.id))
    await db.commit()

    r = await citizen.post(
        f"/vigilancia/incidents/{inc.id}/resolve/",
        json={"resolution": "false_positive", "note": "gato en el patio"},
        headers=ADMIN,
    )
    assert r.status_code == 200, r.text
    ie = (
        await db.execute(
            select(IncidentEvent).where(IncidentEvent.incident_id == inc.id)
        )
    ).scalar_one()
    assert ie.is_fp is True


async def test_incident_assign_unassign(citizen, db):
    """Operador toma el caso: assigned_to queda auditado y visible."""
    from app.domains.vigilancia.models import Incident

    camera_id, _, _ = await _site_and_camera(citizen)
    from app.domains.vigilancia.models import Camera

    cam = await db.get(Camera, camera_id)
    inc = Incident(site_id=cam.site_id, kind="intrusion", severity="med")
    db.add(inc)
    await db.commit()

    r = await citizen.post(f"/vigilancia/incidents/{inc.id}/assign/", headers=ADMIN)
    assert r.status_code == 200, r.text
    assert r.json()["assigned_to"]  # actor staff (admin key)

    r = await citizen.delete(f"/vigilancia/incidents/{inc.id}/assign/", headers=ADMIN)
    assert r.status_code == 200
    assert r.json()["assigned_to"] is None


async def test_stats_hourly_y_trends(citizen, db):
    """El sweep materializa buckets (hora, distrito, kind) y el
    endpoint trends los sirve + métricas SLA del panel."""
    from app.domains.vigilancia.models import Incident, Site
    from app.worker import sweep_stats_hourly

    camera_id, _, _ = await _site_and_camera(citizen)
    from app.domains.vigilancia.models import Camera

    cam = await db.get(Camera, camera_id)
    site = await db.get(Site, cam.site_id)
    site.district_code = "150101"
    db.add_all(
        [
            Incident(
                site_id=site.id,
                kind="intrusion",
                severity="high",
                status="open",
                district_code="150101",
                sla_due_at=datetime.now(UTC) - timedelta(minutes=5),
            ),
            Incident(
                site_id=site.id,
                kind="loitering",
                severity="low",
                status="tracking",
                district_code="150101",
            ),
        ]
    )
    await db.commit()

    n = await sweep_stats_hourly()
    assert n >= 2

    r = await citizen.get("/vigilancia/dashboard/trends/", headers=ADMIN)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["top_districts"][0]["district_code"] == "150101"
    kinds = {k["kind"] for k in body["top_kinds"]}
    assert "intrusion" in kinds and "loitering" in kinds
    assert body["sla_breached_active"] == 1  # el SLA vencido
    assert body["unassigned_active"] == 2


async def test_dashboard_stats_includes_scope_diagnostics(citizen, client, db):
    """Issue #205: el cero del dashboard debe ser explicable — stats
    expone cuántos sitios/cámaras son realmente visibles en el scope."""
    from app.core.auth import StaffScope, staff_scope
    from app.domains.vigilancia.models import Camera, Site
    from app.main import app

    visible = Site(
        owner_user_id="owner-visible",
        name="Sitio federado",
        type="home",
        district_code="150133",
        municipal_opt_in=True,
    )
    hidden = Site(
        owner_user_id="owner-hidden",
        name="Sitio sin consentimiento",
        type="home",
        district_code="150133",
        municipal_opt_in=False,
    )
    db.add_all([visible, hidden])
    await db.flush()
    db.add_all(
        [
            Camera(site_id=visible.id, name="activa", status="active"),
            Camera(site_id=visible.id, name="offline", status="offline"),
            Camera(site_id=visible.id, name="retirada", status="removed"),
            Camera(site_id=hidden.id, name="privada", status="active"),
        ]
    )
    await db.commit()

    app.dependency_overrides[staff_scope] = lambda: StaffScope(
        "police-test", frozenset({"150133"})
    )
    try:
        r = await client.get("/vigilancia/dashboard/stats/")
        assert r.status_code == 200
        body = r.json()
        assert body["active_cameras"] == 1
        assert body["scope"] == {
            "restricted": True,
            "districts": ["150133"],
            "visible_sites": 1,
            "visible_cameras": 2,
        }
    finally:
        app.dependency_overrides.pop(staff_scope, None)


async def test_dashboard_stats_scope_diagnostics_empty_jurisdiction(client):
    """Autoridad sin jurisdicción: fail-closed y diagnóstico explícito,
    nunca una plataforma vacía indistinguible de un error."""
    from app.core.auth import StaffScope, staff_scope
    from app.main import app

    app.dependency_overrides[staff_scope] = lambda: StaffScope(
        "police-sin-distrito", frozenset()
    )
    try:
        r = await client.get("/vigilancia/dashboard/stats/")
        assert r.status_code == 200
        assert r.json()["scope"] == {
            "restricted": True,
            "districts": [],
            "visible_sites": 0,
            "visible_cameras": 0,
        }
    finally:
        app.dependency_overrides.pop(staff_scope, None)
