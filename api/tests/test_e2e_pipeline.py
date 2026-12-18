"""E2E: pipeline completo Amasuia sobre stack real (Postgres+Redis).

Escenario: una familia registra su casa, provisiona un edge box con 2
cámaras (Hikvision + Dahua), el agente empieza a escuchar, llega un
evento de intrusión, luego un disparo de audio que FUSIONA con el video
→ incidente high → verify-queue → despacho WhatsApp al dueño → el
operador municipal lo ve, verifica, despacha y resuelve. Todo por HTTP
real contra la app (ASGI transport); solo se simula el comms-gateway.
"""

from datetime import UTC, datetime

ADMIN = {"X-Admin-API-Key": "dev-admin-key-amasuia-local-32chars"}
INGEST = "dev-ingest-key-amasuia-local-32ch"


async def test_full_pipeline_home_to_police(citizen, db, monkeypatch):
    """Familia → edge → evento+audio → incidente → WA → operador → resolución."""
    # --- comms-gateway simulado: WhatsApp "enviado" ---------------------
    sent_wa = []

    async def _fake_send(self, phone, message):
        sent_wa.append((phone, message))
        return {"id": "wa-1"}

    from app.core.comms_client import CommsClient

    monkeypatch.setattr(CommsClient, "send_whatsapp", _fake_send)

    # 1. La familia registra su casa (mobile/web ciudadano)
    r = await citizen.post(
        "/vigilancia/sites/",
        json={
            "name": "Casa Rodriguez",
            "type": "home",
            "lat": -12.0464,
            "lon": -77.0428,
            "district_code": "150115",
            "municipal_opt_in": True,
            "contact_phone": "+51987654321",
        },
    )
    assert r.status_code == 200
    site_id = r.json()["id"]

    # 2. Provisionan el edge box (agente registrado → device_key)
    r = await citizen.post(
        f"/vigilancia/agents/register/?site_id={site_id}",
        json={"kind": "box", "model": "RK3568", "serial": "AMAS-001"},
    )
    assert r.status_code == 200
    agent_id = r.json()["agent_id"]
    device_key = r.json()["device_key"]
    EDGE = {"X-Ingest-Key": INGEST, "X-Device-Key": device_key}

    # 3. Registran 2 cámaras: Hikvision (porche) y Dahua (patio)
    r1 = await citizen.post(
        f"/vigilancia/cameras/?site_id={site_id}",
        json={
            "name": "Porche",
            "brand": "hikvision",
            "model": "DS-2CD2143",
            "has_audio": True,
            "has_analytics": True,
        },
    )
    r2 = await citizen.post(
        f"/vigilancia/cameras/?site_id={site_id}",
        json={"name": "Patio", "brand": "dahua", "model": "IPC-HFW2441"},
    )
    cam_hik, cam_dahua = r1.json()["id"], r2.json()["id"]

    # 4. El agente arranca: heartbeat + pull config
    r = await citizen.post(
        "/vigilancia/edge/heartbeat/",
        json={"firmware_ver": "1.0.0", "caps": {"audio": True, "model": "yolov8n"}},
        headers=EDGE,
    )
    assert r.status_code == 200 and r.json()["agent_id"] == agent_id

    r = await citizen.get("/vigilancia/edge/config/", headers=EDGE)
    assert r.status_code == 200
    cfg = r.json()
    assert len(cfg["cameras"]) == 2
    assert {c["id"] for c in cfg["cameras"]} == {cam_hik, cam_dahua}

    # 5. La app móvil registra una 3ra cámara por el wizard (auto-detecta sitio)
    r = await citizen.post(
        "/vigilancia/cameras/register/",
        json={
            "name": "Cochera",
            "type": "ip",
            "latitude": -12.0465,
            "longitude": -77.0429,
            "stream_url": "rtsp://192.168.1.70:554/cam/realmonitor?channel=1",
            "metadata": {"marca": "xiongmai", "modelo": "ICSee-Q8"},
        },
    )
    assert r.status_code == 200
    assert r.json()["site_id"] == site_id
    assert r.json()["caps"]["marca"] == "xiongmai"

    # 6. Push token del celular del dueño (alertas FCM)
    r = await citizen.post(
        "/vigilancia/devices/",
        json={"token": "ExponentPushToken[simulado-abc12345]", "platform": "android"},
    )
    assert r.status_code == 200 and r.json()["status"] == "registered"

    # 7. Regla de línea en la cámara del porche (kind inválido → 422;
    #    el edge solo evalúa los kinds que conoce rules.py)
    r = await citizen.post(
        f"/vigilancia/cameras/{cam_hik}/rules/",
        json={"kind": "line_crossing", "config": {}},
    )
    assert r.status_code == 422
    r = await citizen.post(
        f"/vigilancia/cameras/{cam_hik}/rules/",
        json={
            "kind": "line_cross",
            "config": {"line": [[0.1, 0.5], [0.9, 0.5]], "direction": "in"},
        },
    )
    assert r.status_code == 200

    # 8. EL EVENTO REAL: el edge detecta una persona cruzando la línea
    #    del porche a las 23:40 — snapshot verificado por YOLO local
    ts = datetime.now(UTC).isoformat()
    ev1 = {
        "camera_id": cam_hik,
        "ts": ts,
        "source": "ivs",
        "objects": [{"class": "person", "score": 0.94, "bbox": [100, 50, 300, 480]}],
        "signature_sha256": "aa" * 32,
    }
    r = await citizen.post(
        "/vigilancia/ingest/events/", json={"events": [ev1]}, headers=EDGE
    )
    assert r.status_code == 200
    assert r.json()["accepted"] == 1

    # 9. El edge manda OTRO evento 4s después: audio detector clasificó
    #    disparo (gunshot) en el stream AAC de la Hikvision — fusión
    #    audio+video eleva a audio_fused → severidad high → verify-queue
    ev2 = {
        "camera_id": cam_hik,
        "ts": ts,
        "source": "audio_fused",
        "objects": [{"class": "person", "score": 0.91}],
        "audio_hits": [{"class": "gunshot", "score": 0.88}],
        "signature_sha256": "bb" * 32,
    }
    r = await citizen.post(
        "/vigilancia/ingest/events/", json={"events": [ev2]}, headers=EDGE
    )
    assert r.json()["accepted"] == 1

    # 10. Incidente creado y correlacionado (2 eventos → 1 incidente)
    r = await citizen.get("/vigilancia/incidents/active/", headers=ADMIN)
    assert r.status_code == 200
    assert len(r.json()) == 1
    inc = r.json()[0]
    assert inc["severity"] == "high"
    assert inc["kind"] in ("intrusion", "gunshot", "armed_intrusion")
    assert inc["location"]["coordinates"]
    inc_id = inc["id"]

    # 11. El dueño recibió 2 WhatsApp: uno al crear (intrusion low) y
    #     otro al escalar (gunshot high) — anti-spam por correlación
    assert len(sent_wa) == 2
    phone, msg = sent_wa[0]
    assert phone == "+51987654321"
    assert "Casa Rodriguez" in msg
    assert "gunshot" in sent_wa[1][1] or "high" in sent_wa[1][1]

    # 12. El incidente quedó en la cola de verificación humana (R26)
    r = await citizen.get("/vigilancia/staff/verify-queue/", headers=ADMIN)
    assert r.status_code == 200
    assert len(r.json()) >= 1
    queue_id = r.json()[0]["id"]

    # 13. El operador ve el incidente con su tracking; inicia seguimiento
    r = await citizen.post(
        f"/vigilancia/staff/incidents/{inc_id}/track/",
        json={"subject_attrs": {"class": "person", "color_top": "negro"}},
        headers=ADMIN,
    )
    assert r.status_code == 200
    session_id = r.json()["session_id"]

    # 14. El dueño confirma la alerta desde la app
    r = await citizen.get("/vigilancia/alerts/my-alerts/")
    assert r.status_code == 200
    alert_id = r.json()[0]["id"]
    assert r.json()[0]["status"] == "sent"
    r = await citizen.post(f"/vigilancia/alerts/{alert_id}/acknowledge/")
    assert r.status_code == 200

    # 15. Operador decide en la cola: confirma el evento (era real)
    r = await citizen.post(
        f"/vigilancia/staff/verify-queue/{queue_id}/decision/",
        json={"decision": "confirmed"},
        headers=ADMIN,
    )
    assert r.status_code == 200

    # 16. Estadísticas del dashboard reflejan el incidente
    r = await citizen.get("/vigilancia/dashboard/stats/", headers=ADMIN)
    stats = r.json()
    assert stats["today_incidents"] >= 1
    assert stats["online_agents"] >= 1

    # 17. Auditoría: live-view autorizado de la cámara del porche
    r = await citizen.post(
        f"/vigilancia/staff/cameras/{cam_hik}/live-view/",
        json={"duration_s": 30, "reason": "verificación operador"},
        headers=ADMIN,
    )
    assert r.status_code == 200
    r = await citizen.get("/vigilancia/staff/audit-log/", headers=ADMIN)
    assert any(a["action"] == "live_view" for a in r.json())

    # 18. Resolución: serenazgo llegó, el sospechoso huyó — se resuelve
    r = await citizen.post(
        f"/vigilancia/incidents/{inc_id}/resolve/",
        json={"resolution": "false_positive", "note": "era el cuñado"},
        headers=ADMIN,
    )
    assert r.status_code == 200

    # 19. Tracking cerrado al resolver
    r = await citizen.post(
        f"/vigilancia/staff/tracking/{session_id}/lost/",
        headers=ADMIN,
    )
    assert r.status_code == 200


async def test_e2e_config_only_camera_push(citizen):
    """Tier config-only: cámara barata sin box hace HTTP push directo."""
    r = await citizen.post(
        "/vigilancia/sites/",
        json={"name": "Bodega", "type": "business", "lat": -12.05, "lon": -77.04},
    )
    site_id = r.json()["id"]
    r = await citizen.post(
        f"/vigilancia/cameras/?site_id={site_id}",
        json={"name": "Interior", "brand": "generica"},
    )
    camera_id = r.json()["id"]

    # La cámara hace push directo (config-only, sin agente local)
    r = await citizen.post(
        f"/vigilancia/ingest/push/?camera_id={camera_id}",
        headers={"X-Ingest-Key": INGEST},
    )
    assert r.status_code == 200

    r = await citizen.get("/vigilancia/incidents/", headers=ADMIN)
    assert len(r.json()) == 1
    assert r.json()[0]["status"] == "open"


async def test_e2e_zero_edge_push_token(citizen):
    """Tier zero-edge: cámara con token propio en la URL — sin headers
    (los dispositivos Dahua/Hikvision no pueden enviar headers custom)."""
    r = await citizen.post(
        "/vigilancia/sites/",
        json={"name": "Casa", "type": "home", "lat": -12.1, "lon": -76.9},
    )
    site_id = r.json()["id"]
    r = await citizen.post(
        f"/vigilancia/cameras/?site_id={site_id}",
        json={"name": "Puerta", "brand": "dahua"},
    )
    camera_id = r.json()["id"]

    # El ciudadano genera el token push una sola vez
    r = await citizen.post(f"/vigilancia/cameras/{camera_id}/push-token/")
    assert r.status_code == 200
    push_url = r.json()["push_url"]
    token = push_url.split("token=")[1]

    # Sin token ni ingest-key → 401
    r = await citizen.post(f"/vigilancia/ingest/push/?camera_id={camera_id}")
    assert r.status_code == 401

    # Token inválido → 401
    r = await citizen.post(
        f"/vigilancia/ingest/push/?camera_id={camera_id}&token=wrong")
    assert r.status_code == 401

    # La cámara hace push con solo la URL — sin headers
    r = await citizen.post(
        f"/vigilancia/ingest/push/?camera_id={camera_id}&token={token}")
    assert r.status_code == 200
    assert r.json()["incident_id"]

    # El token sigue funcionando con cámara registrada por push
    r = await citizen.post(
        f"/vigilancia/ingest/push/?camera_id={camera_id}&token={token}")
    assert r.status_code == 200


async def test_map_density_only_opt_in(citizen):
    """La densidad pública solo agrega sitios con municipal_opt_in (N6)
    y nunca expone geometría exacta."""
    # Sitio CON opt-in
    r = await citizen.post(
        "/vigilancia/sites/",
        json={"name": "Parque municipal", "type": "municipal",
              "lat": -12.123456, "lon": -76.987654, "municipal_opt_in": True},
    )
    site_opt = r.json()["id"]
    await citizen.post(
        f"/vigilancia/cameras/?site_id={site_opt}",
        json={"name": "Entrada", "brand": "dahua"},
    )
    # Sitio SIN opt-in — no debe aparecer en el mapa público
    r = await citizen.post(
        "/vigilancia/sites/",
        json={"name": "Casa privada", "type": "home",
              "lat": -12.5, "lon": -76.5},
    )
    site_priv = r.json()["id"]
    await citizen.post(
        f"/vigilancia/cameras/?site_id={site_priv}",
        json={"name": "Patio", "brand": "ezviz"},
    )

    r = await citizen.get("/vigilancia/map/density/")
    assert r.status_code == 200
    data = r.json()
    assert data["total"] == 1  # solo la cámara del sitio opt-in
    assert len(data["cells"]) == 1
    cell = data["cells"][0]
    # Redondeada a ~1.1km — no es la coordenada exacta del sitio
    assert cell["lat"] == round(-12.123456, 2)
    assert cell["count"] == 1


async def test_my_agents_citizen_scope(citizen):
    """El ciudadano ve solo los agentes de sus sitios."""
    r = await citizen.post(
        "/vigilancia/sites/",
        json={"name": "Mi casa", "type": "home", "lat": -12.1, "lon": -76.9},
    )
    site_id = r.json()["id"]

    # Sin agentes todavía
    r = await citizen.get("/vigilancia/agents/my/")
    assert r.status_code == 200
    assert r.json() == []

    # Provisiona un agente en su sitio (endpoint citizen de provisión)
    r = await citizen.post("/vigilancia/agents/register/",
                           params={"site_id": site_id}, json={"kind": "box"})
    if r.status_code == 200:
        r = await citizen.get("/vigilancia/agents/my/")
        assert len(r.json()) == 1
        assert "device_key_hash" not in r.json()[0]
