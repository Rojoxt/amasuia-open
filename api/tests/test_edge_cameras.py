"""POST /vigilancia/edge/cameras/ — alta de cámaras por el propio edge.

Cubre el wizard de primer arranque (spec EDGE-WIZARD-SETUP): el agente
descubre/provisiona el dispositivo en la LAN del hogar y lo registra
bajo su sitio con device_key — sin que el ciudadano abra la web.
"""

import pytest

INGEST = "dev-ingest-key-amasuia-local-32ch"


async def _site_and_agent(citizen) -> tuple[int, str]:
    r = await citizen.post(
        "/vigilancia/sites/",
        json={
            "name": "Casa Wizard",
            "lat": -15.84,
            "lon": -70.02,
            "district_code": "211101",
            "municipal_opt_in": False,
        },
    )
    site_id = r.json()["id"]
    r = await citizen.post(
        f"/vigilancia/agents/register/?site_id={site_id}", json={"kind": "box"}
    )
    return site_id, r.json()["device_key"]


@pytest.mark.asyncio
async def test_edge_register_camera_crea_bajo_su_sitio(citizen):
    site_id, device_key = await _site_and_agent(citizen)
    edge = {"X-Ingest-Key": INGEST, "X-Device-Key": device_key}

    r = await citizen.post(
        "/vigilancia/edge/cameras/",
        json={
            "name": "XVR patio ch4",
            "brand": "dahua",
            "model": "XVR5104HS-I",
            "zone_hint": "192.168.1.29",
        },
        headers=edge,
    )
    assert r.status_code == 200
    cam = r.json()
    assert cam["status"] == "active" and "deduped" not in cam

    # Visible en /edge/config/ del propio agente con su id real.
    cfg = await citizen.get("/vigilancia/edge/config/", headers=edge)
    ids = [c["id"] for c in cfg.json()["cameras"]]
    assert cam["id"] in ids
    assert site_id is not None  # sanity: el sitio existe


@pytest.mark.asyncio
async def test_edge_register_camera_dedup_por_ip(citizen):
    _, device_key = await _site_and_agent(citizen)
    edge = {"X-Ingest-Key": INGEST, "X-Device-Key": device_key}
    payload = {
        "name": "Frente",
        "brand": "ezviz",
        "zone_hint": "192.168.1.30",
    }
    r1 = await citizen.post("/vigilancia/edge/cameras/", json=payload, headers=edge)
    r2 = await citizen.post("/vigilancia/edge/cameras/", json=payload, headers=edge)
    assert r1.json()["id"] == r2.json()["id"]
    assert r2.json().get("deduped") is True


@pytest.mark.asyncio
async def test_edge_register_camera_dedup_por_ip_y_canal(citizen):
    """Un XVR de N canales registra N cámaras con la misma IP: ch1
    reusa la cámara existente (sin channel → default 1) y los demás
    canales crean cámaras nuevas."""
    _, device_key = await _site_and_agent(citizen)
    edge = {"X-Ingest-Key": INGEST, "X-Device-Key": device_key}
    ip = "192.168.18.30"

    r1 = await citizen.post(
        "/vigilancia/edge/cameras/",
        json={"name": "dahua ch1", "brand": "dahua", "zone_hint": ip,
              "caps": {"channel": 1}},
        headers=edge,
    )
    # Otro canal, misma IP → cámara nueva (no dedup).
    r3 = await citizen.post(
        "/vigilancia/edge/cameras/",
        json={"name": "dahua ch3", "brand": "dahua", "zone_hint": ip,
              "caps": {"channel": 3}},
        headers=edge,
    )
    assert r3.json()["id"] != r1.json()["id"]
    assert "deduped" not in r3.json()

    # Re-registrar ch3 → dedup al id que ya existe.
    r3b = await citizen.post(
        "/vigilancia/edge/cameras/",
        json={"name": "dahua ch3", "brand": "dahua", "zone_hint": ip,
              "caps": {"channel": 3}},
        headers=edge,
    )
    assert r3b.json()["id"] == r3.json()["id"]
    assert r3b.json().get("deduped") is True

    # Re-registrar ch1 → dedup al primer id.
    r1b = await citizen.post(
        "/vigilancia/edge/cameras/",
        json={"name": "dahua ch1", "brand": "dahua", "zone_hint": ip,
              "caps": {"channel": 1}},
        headers=edge,
    )
    assert r1b.json()["id"] == r1.json()["id"]
    assert r1b.json().get("deduped") is True


@pytest.mark.asyncio
async def test_edge_register_camera_canal_1_enriquece_camara_legacy(citizen):
    """Cámara registrada sin channel (cuando el XVR era un solo
    dispositivo) matchea el ch1 del re-aprovisionamiento y se
    enriquece con marca/modelo/caps reales — sin duplicado."""
    _, device_key = await _site_and_agent(citizen)
    edge = {"X-Ingest-Key": INGEST, "X-Device-Key": device_key}
    ip = "192.168.18.40"

    r_old = await citizen.post(
        "/vigilancia/edge/cameras/",
        json={"name": "generic 40", "brand": "generic_rtsp", "zone_hint": ip},
        headers=edge,
    )
    r_new = await citizen.post(
        "/vigilancia/edge/cameras/",
        json={
            "name": "dahua ch1",
            "brand": "dahua",
            "model": "XVR5216",
            "zone_hint": ip,
            "caps": {"channel": 1, "channels": 16},
        },
        headers=edge,
    )
    assert r_new.json()["id"] == r_old.json()["id"]
    assert r_new.json().get("deduped") is True
    assert r_new.json().get("enriched") is True

    cfg = await citizen.get("/vigilancia/edge/config/", headers=edge)
    cam = next(c for c in cfg.json()["cameras"] if c["id"] == r_old.json()["id"])
    assert cam["brand"] == "dahua"


@pytest.mark.asyncio
async def test_edge_register_camera_sin_auth_401(client):
    r = await client.post("/vigilancia/edge/cameras/", json={"brand": "dahua"})
    assert r.status_code == 401


@pytest.mark.asyncio
async def test_edge_register_camera_stream_url_sin_credenciales(citizen):
    """Las credenciales embebidas en stream_url no se persisten (R11)."""
    _, device_key = await _site_and_agent(citizen)
    edge = {"X-Ingest-Key": INGEST, "X-Device-Key": device_key}
    r = await citizen.post(
        "/vigilancia/edge/cameras/",
        json={
            "name": "RTSP",
            "stream_url": "rtsp://admin:SECRETA@192.168.1.50:554/Streaming/Channels/101",
        },
        headers=edge,
    )
    assert r.status_code == 200
    cfg = await citizen.get("/vigilancia/edge/config/", headers=edge)
    cam = next(c for c in cfg.json()["cameras"] if c["id"] == r.json()["id"])
    assert "SECRETA" not in (cam.get("stream_main") or "")
