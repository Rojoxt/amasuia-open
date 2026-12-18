"""T60: cola de procesamiento de media — clip → job → worker → result."""

import base64
import hashlib

from sqlalchemy import select

ADMIN = {"X-Admin-API-Key": "dev-admin-key-amasuia-local-32chars"}
INGEST = "dev-ingest-key-amasuia-local-32ch"

_CLIP = b"fake-mp4-bytes" * 100  # sin boxes mvhd → duration_s=None


async def _rig(citizen):
    """site+agent+cámara + evento; devuelve (camera_id, event_id, headers)."""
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
    headers = {"X-Ingest-Key": INGEST, "X-Device-Key": device_key}
    return camera_id, headers


async def _upload_clip(client, headers, camera_id, event_id=None):
    clip = base64.b64encode(_CLIP).decode()
    body = {
        "camera_id": camera_id,
        "ts": "2026-10-15T20:00:05+00:00",
        "clip_b64": clip,
    }
    if event_id:
        body["event_id"] = event_id
    return await client.post("/vigilancia/edge/clips/", headers=headers, json=body)


async def _ingest_event(client, headers, camera_id) -> int:
    r = await client.post(
        "/vigilancia/ingest/events/",
        headers=headers,
        json={
            "events": [
                {"camera_id": camera_id, "ts": "2026-10-15T20:00:00+00:00",
                 "source": "ivs"}
            ]
        },
    )
    assert r.status_code == 200
    from app.database import SessionLocal
    from app.domains.vigilancia.models import Event

    async with SessionLocal() as db:
        ev = (
            await db.execute(
                select(Event).where(Event.camera_id == camera_id)
            )
        ).scalars().first()
        return ev.id


async def test_clip_upload_enqueues_probe_job(citizen, client, db):
    camera_id, headers = await _rig(citizen)
    event_id = await _ingest_event(client, headers, camera_id)
    r = await _upload_clip(client, headers, camera_id, event_id)
    assert r.status_code == 200

    from app.domains.vigilancia.models import MediaJob

    job = (
        await db.execute(select(MediaJob).where(MediaJob.event_id == event_id))
    ).scalars().one()
    assert job.kind == "probe"
    assert job.status == "queued"


async def test_enqueue_is_idempotent(citizen, client, db):
    """Mismo evento + kind + version → un solo job aunque reintente."""
    camera_id, headers = await _rig(citizen)
    event_id = await _ingest_event(client, headers, camera_id)
    await _upload_clip(client, headers, camera_id, event_id)
    await _upload_clip(client, headers, camera_id, event_id)

    from app.domains.vigilancia.models import MediaJob

    jobs = (
        await db.execute(select(MediaJob).where(MediaJob.event_id == event_id))
    ).scalars().all()
    assert len(jobs) == 1


async def test_worker_probe_completes_job(citizen, client, db):
    camera_id, headers = await _rig(citizen)
    event_id = await _ingest_event(client, headers, camera_id)
    await _upload_clip(client, headers, camera_id, event_id)

    from app.worker import process_pending

    # probe se procesa y encadena transcode (falla con clip falso →
    # reintento) — la pasada drena ambos mensajes.
    assert await process_pending(consumer="test-w") >= 1

    from app.domains.vigilancia.models import MediaJob

    job = (
        await db.execute(
            select(MediaJob).where(
                MediaJob.event_id == event_id, MediaJob.kind == "probe"
            )
        )
    ).scalars().one()
    assert job.status == "done"
    assert job.result["size_bytes"] == len(_CLIP)
    assert job.result["sha256"] == hashlib.sha256(_CLIP).hexdigest()
    assert job.result["duration_s"] is None  # bytes falsos sin mvhd


async def test_transcode_pipeline_and_media_endpoint(citizen, client, db):
    """probe → transcode: mp4 real → web_key + poster; endpoint los sirve."""
    import shutil
    import subprocess
    import tempfile
    from pathlib import Path

    if not shutil.which("ffmpeg"):
        import pytest

        pytest.skip("ffmpeg no disponible en el entorno de test")
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "src.mp4"
        subprocess.run(
            [
                "ffmpeg", "-y", "-f", "lavfi",
                "-i", "testsrc=duration=1.2:size=320x240:rate=10",
                "-pix_fmt", "yuv420p", str(src),
            ],
            check=True, capture_output=True,
        )
        real_clip = src.read_bytes()

    camera_id, headers = await _rig(citizen)
    event_id = await _ingest_event(client, headers, camera_id)
    clip = base64.b64encode(real_clip).decode()
    r = await client.post(
        "/vigilancia/edge/clips/",
        headers=headers,
        json={
            "camera_id": camera_id,
            "ts": "2026-10-15T20:00:05+00:00",
            "clip_b64": clip,
            "event_id": event_id,
        },
    )
    assert r.status_code == 200

    from app.worker import process_pending

    # probe corre y encadena transcode; la segunda pasada drena el
    # mensaje encolado durante la primera (la cola ya lo tenía dentro).
    await process_pending(consumer="test-t1")
    await process_pending(consumer="test-t2")

    from app.domains.vigilancia.models import MediaJob

    jobs = (
        await db.execute(
            select(MediaJob).where(MediaJob.event_id == event_id)
        )
    ).scalars().all()
    by_kind = {j.kind: j for j in jobs}
    assert by_kind["probe"].status == "done"
    assert by_kind["transcode"].status == "done"
    assert by_kind["probe"].result["duration_s"] is not None
    assert by_kind["transcode"].result["web_key"].startswith("web/")
    assert by_kind["transcode"].result["poster_key"].startswith("posters/")

    r = await citizen.get(f"/vigilancia/events/{event_id}/media/clip_web/")
    assert r.status_code == 200
    assert r.content[:12].find(b"ftyp") > 0  # mp4 válido
    r = await citizen.get(f"/vigilancia/events/{event_id}/media/poster/")
    assert r.status_code == 200
    assert r.content[:2] == b"\xff\xd8"  # jpeg


def _jpeg(seed: int) -> bytes:
    """JPEG con textura determinista por seed — pHash distinto por escena
    (una imagen sólida produce hash cero sin importar el brillo)."""
    import io

    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(seed)
    arr = rng.integers(0, 255, (64, 64), dtype=np.uint8)
    buf = io.BytesIO()
    Image.fromarray(arr, "L").save(buf, "JPEG")
    return buf.getvalue()


async def test_phash_detects_same_scene():
    from app.core.imaging import hamming, phash
    from app.domains.vigilancia.service import SCENE_DEDUP_MAX_HAMMING

    a, b = _jpeg(30), _jpeg(200)
    assert phash(a) == phash(a)  # determinista
    d = hamming(phash(a), phash(b))
    # escenas distintas quedan por encima del umbral de dedup
    assert d is not None and d > SCENE_DEDUP_MAX_HAMMING
    # misma escena recomprimida (otros bytes, mismo contenido) → ~igual
    import io

    from PIL import Image

    reenc = io.BytesIO()
    Image.open(io.BytesIO(a)).save(reenc, "JPEG", quality=25)
    d2 = hamming(phash(a), phash(reenc.getvalue()))
    assert d2 is not None and d2 <= SCENE_DEDUP_MAX_HAMMING
    assert phash(b"no-jpeg") is None


async def _ingest_with_snapshot(client, headers, camera_id, snap_b64, ts):
    return await client.post(
        "/vigilancia/ingest/events/",
        headers=headers,
        json={
            "events": [
                {"camera_id": camera_id, "ts": ts,
                 "source": "ivs", "snapshot_b64": snap_b64}
            ]
        },
    )


async def test_scene_dedup_links_to_open_incident(citizen, client, db):
    """Misma escena con incidente abierto → se enlaza, no duplica."""
    camera_id, headers = await _rig(citizen)
    snap = base64.b64encode(_jpeg(90)).decode()
    r = await _ingest_with_snapshot(
        client, headers, camera_id, snap, "2026-10-15T20:00:00+00:00"
    )
    assert r.json()["incidents_created"] == 1
    # mismo frame minutos después — la ventana de correlación normal
    # también lo agruparía, el dedup garantiza el enlace
    r = await _ingest_with_snapshot(
        client, headers, camera_id, snap, "2026-10-15T20:04:00+00:00"
    )
    assert r.json()["incidents_created"] == 0
    from app.domains.vigilancia.models import IncidentEvent

    links = (await db.execute(select(IncidentEvent))).scalars().all()
    assert len(links) == 2
    assert links[0].incident_id == links[1].incident_id


async def test_scene_dedup_no_new_incident_after_close(citizen, client, db):
    """Incidente cerrado + misma escena → evento correlated, sin incidente."""
    camera_id, headers = await _rig(citizen)
    snap = base64.b64encode(_jpeg(90)).decode()
    await _ingest_with_snapshot(
        client, headers, camera_id, snap, "2026-10-15T20:00:00+00:00"
    )
    # cierra el incidente — la correlación temporal ya no aplica;
    # solo el pHash puede evitar el re-spawn
    from app.domains.vigilancia.models import Incident

    inc = (await db.execute(select(Incident))).scalars().one()
    inc.status = "resolved"
    await db.commit()

    r = await _ingest_with_snapshot(
        client, headers, camera_id, snap, "2026-10-15T20:40:00+00:00"
    )
    assert r.json()["incidents_created"] == 0
    # y una escena DISTINTA sí abre incidente nuevo
    other = base64.b64encode(_jpeg(10)).decode()
    r = await _ingest_with_snapshot(
        client, headers, camera_id, other, "2026-10-15T20:45:00+00:00"
    )
    assert r.json()["incidents_created"] == 1


async def test_storage_consistency_sweep(citizen, client, db):
    """T63: key referenciada pero ausente en storage → reportada."""
    camera_id, headers = await _rig(citizen)
    event_id = await _ingest_event(client, headers, camera_id)
    from app.domains.vigilancia.models import Event

    ev = await db.get(Event, event_id)
    ev.snapshot_key = "snapshots/inexistente.jpg"
    ev.clip_key = None
    await db.commit()

    from app.worker import sweep_storage_consistency

    res = await sweep_storage_consistency()
    assert (event_id, "snapshots/inexistente.jpg") in res["missing"]


async def test_mp4_duration_parser():
    """mvhd v0 sintético: timescale=1000, duration=12000 → 12.0s."""
    from app.worker import mp4_duration_s

    mvhd = (
        (32).to_bytes(4, "big") + b"mvhd"
        + b"\x00\x00\x00\x00"  # version+flags
        + b"\x00" * 8  # ctime+mtime
        + (1000).to_bytes(4, "big")
        + (12000).to_bytes(4, "big")
    )
    moov = (8 + len(mvhd)).to_bytes(4, "big") + b"moov" + mvhd
    ftyp = (24).to_bytes(4, "big") + b"ftyp" + b"isom" + b"\x00" * 12
    assert mp4_duration_s(ftyp + moov) == 12.0
    assert mp4_duration_s(b"garbage") is None


async def test_cameras_bulk_endpoint(citizen):
    """T68: N canales activos del XVR en una sola llamada."""
    r = await citizen.post(
        "/vigilancia/sites/",
        json={"name": "Tienda", "type": "business", "lat": -12.05, "lon": -77.03},
    )
    site_id = r.json()["id"]
    r = await citizen.post(
        f"/vigilancia/cameras/bulk/?site_id={site_id}",
        json={
            "items": [
                {"name": "Entrada 1", "brand": "dahua", "zone_hint": "xvr-ch1"},
                {"name": "Entrada 3", "brand": "dahua", "zone_hint": "xvr-ch3"},
                {"name": "Entrada 4", "brand": "dahua", "zone_hint": "xvr-ch4"},
            ]
        },
    )
    assert r.status_code == 200
    created = r.json()["created"]
    assert len(created) == 3
    # heredan la ubicación del sitio — listado las muestra ubicadas
    cams = (await citizen.get("/vigilancia/cameras/")).json()
    assert all(c["location"] is not None for c in cams)
    # sitio ajeno → 404
    r = await citizen.post(
        "/vigilancia/cameras/bulk/?site_id=9999", json={"items": [{"name": "X1"}]}
    )
    assert r.status_code == 404


async def test_cameras_bulk_dedup_ip(citizen):
    """Un dispositivo ya registrado con esa IP no crea fila gemela —
    el discovery vuelve a ofrecerlo si el usuario registró antes."""
    r = await citizen.post(
        "/vigilancia/sites/",
        json={"name": "Casa", "type": "home", "lat": -12.05, "lon": -77.03},
    )
    site_id = r.json()["id"]
    r = await citizen.post(
        f"/vigilancia/cameras/bulk/?site_id={site_id}",
        json={
            "items": [
                {
                    "name": "Cochera",
                    "brand": "dahua",
                    "zone_hint": "192.168.1.29",
                    "stream_url": "rtsp://192.168.1.29:554/ch1",
                },
                {"name": "Patio", "brand": "ezviz", "zone_hint": "192.168.1.30"},
            ]
        },
    )
    assert r.status_code == 200
    assert len(r.json()["created"]) == 2
    # Segunda corrida con los mismos dispositivos → skipped, no duplica
    r = await citizen.post(
        f"/vigilancia/cameras/bulk/?site_id={site_id}",
        json={
            "items": [
                {
                    "name": "generic_rtsp 192.168.1.29",
                    "brand": "generica",
                    "zone_hint": "192.168.1.29",
                    "stream_url": "rtsp://192.168.1.29:554/Streaming/Channels/101",
                },
                {"name": "generic_rtsp 192.168.1.30", "brand": "generica",
                 "zone_hint": "192.168.1.30"},
                {"name": "Nueva 192.168.1.31", "brand": "generica",
                 "zone_hint": "192.168.1.31"},
            ]
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert len(body["created"]) == 1
    assert len(body["skipped"]) == 2
    cams = (await citizen.get("/vigilancia/cameras/")).json()
    assert len(cams) == 3


async def test_mediaq_backpressure(citizen, client, db, monkeypatch):
    """T67: cola llena → enqueue descarta y cuenta el drop."""
    from app.domains.vigilancia import mediaq
    from app.domains.vigilancia.models import MediaJob

    monkeypatch.setattr(mediaq, "MAX_PENDING", 2)
    camera_id, headers = await _rig(citizen)
    event_id = await _ingest_event(client, headers, camera_id)
    # llena la cola
    for kind in ("probe", "transcode"):
        assert await mediaq.enqueue(db, event_id, kind) is not None
    # siguiente cae por backpressure
    assert await mediaq.enqueue(db, event_id, "detect") is None
    dropped = (
        await db.execute(select(MediaJob).where(MediaJob.kind == "detect"))
    ).scalars().all()
    assert dropped == []


async def test_phash_backfill(citizen, client, db):
    """Evento histórico con binario pero sin phash → lo calcula."""
    camera_id, headers = await _rig(citizen)
    snap = base64.b64encode(_jpeg(77)).decode()
    await _ingest_with_snapshot(
        client, headers, camera_id, snap, "2026-10-15T21:00:00+00:00"
    )
    from app.domains.vigilancia.models import Event

    ev = (
        await db.execute(select(Event).where(Event.camera_id == camera_id))
    ).scalars().one()
    # simula registro anterior a T65
    ev.snapshot_phash = None
    await db.commit()

    from app.worker import backfill_phash

    assert await backfill_phash() == 1
    await db.refresh(ev)
    assert ev.snapshot_phash and ev.snapshot_phash != ""
    # segunda pasada no lo toca (ya tiene hash)
    assert await backfill_phash() == 0


async def test_clip_jobs_backfill(citizen, client, db):
    """Clip anterior al pipeline → backfill encola su probe."""
    from sqlalchemy import delete

    from app.domains.vigilancia.models import MediaJob

    camera_id, headers = await _rig(citizen)
    event_id = await _ingest_event(client, headers, camera_id)
    await _upload_clip(client, headers, camera_id, event_id)
    # borra el job creado por el upload — simula clip pre-pipeline
    await db.execute(delete(MediaJob))
    await db.commit()

    from app.worker import backfill_clip_jobs

    assert await backfill_clip_jobs() == 1
    job = (
        await db.execute(
            select(MediaJob).where(
                MediaJob.event_id == event_id, MediaJob.kind == "probe"
            )
        )
    ).scalars().one()
    assert job.status == "queued"
    # idempotente: segunda pasada no encola de nuevo
    assert await backfill_clip_jobs() == 0


async def test_profile_get_and_patch(citizen):
    """Perfil editable compartido vecino/autoridad (upsert parcial)."""
    r = await citizen.get("/vigilancia/me/profile/")
    assert r.status_code == 200
    assert r.json()["sub"]
    assert r.json()["display_name"] is None

    r = await citizen.patch(
        "/vigilancia/me/profile/",
        json={"display_name": "Jair Vecino", "phone": "+51 999 000"},
    )
    assert r.status_code == 200
    assert r.json()["display_name"] == "Jair Vecino"

    r = await citizen.get("/vigilancia/me/profile/")
    assert r.json()["display_name"] == "Jair Vecino"
    assert r.json()["phone"] == "+51 999 000"

    # patch parcial conserva el campo no enviado
    r = await citizen.patch("/vigilancia/me/profile/", json={"phone": "+51 111"})
    assert r.json()["phone"] == "+51 111"
    assert r.json()["display_name"] == "Jair Vecino"


async def test_signal_lost_opens_incident_and_offlines_camera(citizen, client, db):
    """T68: VideoLoss del XVR → cámara offline + incidente dedicado."""
    from app.domains.vigilancia.models import Camera, Incident

    camera_id, headers = await _rig(citizen)
    r = await client.post(
        "/vigilancia/ingest/events/",
        headers=headers,
        json={
            "events": [
                {"camera_id": camera_id, "ts": "2026-10-16T10:00:00+00:00",
                 "source": "signal_lost"}
            ]
        },
    )
    assert r.status_code == 200
    assert r.json()["accepted"] == 1
    assert r.json()["incidents_created"] == 1

    cam = await db.get(Camera, camera_id)
    assert cam.status == "offline"
    inc = (
        await db.execute(select(Incident))
    ).scalars().one()
    assert inc.kind == "camera_signal_lost"
    assert inc.status == "open"


async def test_signal_restored_resolves_and_reactivates(citizen, client, db):
    """VideoLoss Stop → incidente resuelto, cámara de vuelta a active."""
    from app.domains.vigilancia.models import Camera, Incident

    camera_id, headers = await _rig(citizen)
    for ts, src in (
        ("2026-10-16T11:00:00+00:00", "signal_lost"),
        ("2026-10-16T11:05:00+00:00", "signal_restored"),
    ):
        r = await client.post(
            "/vigilancia/ingest/events/",
            headers=headers,
            json={"events": [
                {"camera_id": camera_id, "ts": ts, "source": src}
            ]},
        )
        assert r.status_code == 200

    cam = await db.get(Camera, camera_id)
    assert cam.status == "active"
    inc = (
        await db.execute(select(Incident))
    ).scalars().one()
    assert inc.kind == "camera_signal_lost"
    assert inc.status == "resolved"
    assert inc.resolved_at is not None


async def test_camera_delete_soft_con_evidencia(citizen):
    """Eliminar una cámara con eventos NO borra la evidencia: queda
    'removed' y desaparece de la lista, pero el evento firmado sigue."""
    camera_id, headers = await _rig(citizen)
    r = await citizen.post(
        "/vigilancia/ingest/events/",
        headers=headers,
        json={"events": [
            {"camera_id": camera_id, "ts": "2026-10-15T21:00:00+00:00",
             "source": "ivs"}
        ]},
    )
    assert r.status_code == 200

    r = await citizen.delete(f"/vigilancia/cameras/{camera_id}/")
    assert r.status_code == 204

    # Fuera del inventario…
    cams = (await citizen.get("/vigilancia/cameras/")).json()
    assert all(c["id"] != camera_id for c in cams)
    # …pero la fila y su evento sobreviven (cadena de custodia)
    from app.database import SessionLocal
    from app.domains.vigilancia.models import Camera, Event

    async with SessionLocal() as db:
        cam = await db.get(Camera, camera_id)
        assert cam is not None and cam.status == "removed"
        ev = (
            await db.execute(
                select(Event).where(Event.camera_id == camera_id)
            )
        ).scalars().all()
        assert len(ev) == 1


async def test_camera_delete_hard_sin_evidencia(citizen):
    """Cámara sin eventos: borrado físico completo."""
    camera_id, _ = await _rig(citizen)
    r = await citizen.delete(f"/vigilancia/cameras/{camera_id}/")
    assert r.status_code == 204

    from app.database import SessionLocal
    from app.domains.vigilancia.models import Camera

    async with SessionLocal() as db:
        assert await db.get(Camera, camera_id) is None


async def test_camera_delete_ajena_404(citizen, db):
    """La cámara de otro propietario ni siquiera es visible (404)."""
    from app.domains.vigilancia.models import Camera, Site

    site = Site(owner_user_id="otro-owner", name="Ajena", district_code="150101")
    db.add(site)
    await db.flush()
    cam = Camera(site_id=site.id, name="Ajena", status="active")
    db.add(cam)
    await db.commit()

    r = await citizen.delete(f"/vigilancia/cameras/{cam.id}/")
    assert r.status_code == 404


async def test_event_thumb_derivado(citizen):
    """La galería pide 'thumb': JPEG reducido servido sin tocar el
    original firmado (el modal sigue cargando 'snapshot' completo)."""
    camera_id, headers = await _rig(citizen)
    orig = _jpeg(50)
    r = await _ingest_with_snapshot(
        citizen, headers, camera_id, base64.b64encode(orig).decode(),
        "2026-10-15T22:00:00+00:00")
    assert r.status_code == 200
    evs = (await citizen.get("/vigilancia/events/my/")).json()
    ev_id = evs[0]["id"]

    r = await citizen.get(f"/vigilancia/events/{ev_id}/media/thumb/")
    assert r.status_code == 200 and r.content[:2] == b"\xff\xd8"
    # el original sigue intacto y descargable
    r3 = await citizen.get(f"/vigilancia/events/{ev_id}/media/snapshot/")
    assert r3.status_code == 200 and r3.content == orig


async def test_purge_media_propietario(citizen):
    """Borrado propio por selección: binarios fuera, evento firmado
    sobrevive. Con caso abierto se omite (legal); tras resolver, purga."""
    camera_id, headers = await _rig(citizen)
    r = await _ingest_with_snapshot(
        citizen, headers, camera_id, base64.b64encode(_jpeg(60)).decode(),
        "2026-10-15T23:00:00+00:00")
    assert r.status_code == 200
    evs = (await citizen.get("/vigilancia/events/my/")).json()
    ev_id = evs[0]["id"]

    # Con incidente abierto → legal hold de caso, se omite
    r = await citizen.post("/vigilancia/events/purge-media/",
                           json={"event_ids": [ev_id]})
    assert r.status_code == 200
    assert r.json()["purged"] == []
    assert r.json()["skipped"][0]["reason"] == "open_incident"

    # Resuelto el incidente (staff resuelve con admin) → purge permitido
    inc = (await citizen.get("/vigilancia/incidents/", headers=ADMIN)).json()[0]
    r = await citizen.post(
        f"/vigilancia/incidents/{inc['id']}/resolve/",
        headers=ADMIN, json={"resolution": "resolved"})
    assert r.status_code == 200

    r = await citizen.post("/vigilancia/events/purge-media/",
                           json={"event_ids": [ev_id, 999999]})
    assert r.status_code == 200
    body = r.json()
    assert ev_id in body["purged"]
    assert body["skipped"] == [{"event_id": 999999, "reason": "not_found"}]

    # el medio ya no descarga pero el evento firmado sigue listado
    r = await citizen.get(f"/vigilancia/events/{ev_id}/media/snapshot/")
    assert r.status_code == 404
    evs = (await citizen.get("/vigilancia/events/my/")).json()
    assert not evs[0].get("has_snapshot")


async def test_pipeline_metrics(citizen, db):
    """T66: GET /staff/pipeline-metrics/ expone latencia por kind,
    dropped de mediaq y fp_rate del verify-queue."""
    from datetime import UTC, datetime, timedelta

    from geoalchemy2 import WKTElement

    from app.domains.vigilancia.models import (
        Camera,
        Event,
        MediaJob,
        Site,
        VerifyQueue,
    )

    site = Site(
        owner_user_id="citizen-m", name="Casa", type="home",
        geom=WKTElement("POINT(-77.0 -12.0)", srid=4326),
    )
    db.add(site)
    await db.flush()
    cam = Camera(site_id=site.id, name="Patio", brand="dahua")
    db.add(cam)
    await db.flush()
    ev = Event(
        camera_id=cam.id, site_id=site.id,
        ts=datetime.now(UTC), source="test", objects=[],
    )
    db.add(ev)
    await db.flush()
    now = datetime.now(UTC)
    db.add_all(
        [
            MediaJob(
                event_id=ev.id, kind="probe", status="done",
                queued_at=now - timedelta(seconds=12),
                started_at=now - timedelta(seconds=10),
                finished_at=now - timedelta(seconds=2),
            ),
            MediaJob(
                event_id=ev.id, kind="probe", model_version="v2",
                status="failed",
                queued_at=now - timedelta(seconds=30),
                finished_at=now - timedelta(seconds=25),
                last_error="x",
            ),
            MediaJob(
                event_id=ev.id, kind="detect", status="queued",
                queued_at=now,
            ),
        ]
    )
    db.add_all(
        [
            VerifyQueue(event_id=ev.id, status="confirmed",
                        decided_at=now),
            VerifyQueue(event_id=ev.id, status="rejected",
                        decided_at=now),
            VerifyQueue(event_id=ev.id, status="rejected",
                        decided_at=now),
        ]
    )
    await db.commit()

    r = await citizen.get("/vigilancia/staff/pipeline-metrics/", headers=ADMIN)
    assert r.status_code == 200
    body = r.json()
    assert body["window_hours"] == 24
    assert body["jobs"]["probe"]["total"] == 2
    assert body["jobs"]["probe"]["done"] == 1
    assert body["jobs"]["probe"]["failed"] == 1
    assert body["jobs"]["probe"]["avg_s"] == 7.5  # (10s + 5s)/2
    assert body["jobs"]["detect"]["queued"] == 1
    assert body["fp_rate"] == 0.6667  # 2 rejected / 3 decided
    assert "mediaq_dropped" in body


async def test_signal_flap_reabre_mismo_incidente(citizen, client, db):
    """Episodio de flap: caídas repetidas de la MISMA cámara reabren el
    mismo incidente en vez de crear uno por caída (piloto Jimmy: 6
    caídas en 75 min eran 6 incidents idénticos)."""
    from app.domains.vigilancia.models import Incident, IncidentEvent

    camera_id, headers = await _rig(citizen)
    for ts, src in (
        ("2026-10-16T10:00:00+00:00", "signal_lost"),
        ("2026-10-16T10:05:00+00:00", "signal_restored"),
        ("2026-10-16T10:10:00+00:00", "signal_lost"),
        ("2026-10-16T10:15:00+00:00", "signal_restored"),
        ("2026-10-16T10:20:00+00:00", "signal_lost"),
    ):
        r = await client.post(
            "/vigilancia/ingest/events/",
            headers=headers,
            json={"events": [
                {"camera_id": camera_id, "ts": ts, "source": src}
            ]},
        )
        assert r.status_code == 200

    incs = (
        await db.execute(
            select(Incident).where(Incident.kind == "camera_signal_lost")
        )
    ).scalars().all()
    assert len(incs) == 1
    inc = incs[0]
    assert inc.status == "open"
    assert inc.resolved_at is None
    links = (
        await db.execute(
            select(IncidentEvent).where(IncidentEvent.incident_id == inc.id)
        )
    ).scalars().all()
    assert len(links) == 3  # las tres caídas enlazadas al mismo incidente


async def test_signal_flap_fuera_de_ventana_crea_nuevo(citizen, client, db):
    """Resuelto hace más de SIGNAL_FLAP_WINDOW (o nunca resuelto por
    flap) → la caída nueva SÍ abre un incidente nuevo."""
    from datetime import UTC, datetime, timedelta

    from app.domains.vigilancia import service
    from app.domains.vigilancia.models import Incident

    camera_id, headers = await _rig(citizen)
    for ts, src in (
        ("2026-10-16T10:00:00+00:00", "signal_lost"),
        ("2026-10-16T10:05:00+00:00", "signal_restored"),
    ):
        r = await client.post(
            "/vigilancia/ingest/events/",
            headers=headers,
            json={"events": [
                {"camera_id": camera_id, "ts": ts, "source": src}
            ]},
        )
        assert r.status_code == 200

    inc = (
        await db.execute(select(Incident))
    ).scalars().one()
    # Simulamos que la resolución fue hace más que la ventana de flap
    inc.resolved_at = (
        datetime.now(UTC) - service.SIGNAL_FLAP_WINDOW - timedelta(minutes=1)
    )
    await db.commit()

    r = await client.post(
        "/vigilancia/ingest/events/",
        headers=headers,
        json={"events": [
            {"camera_id": camera_id, "ts": "2026-10-16T14:00:00+00:00",
             "source": "signal_lost"}
        ]},
    )
    assert r.status_code == 200
    assert r.json()["incidents_created"] == 1
    incs = (
        await db.execute(
            select(Incident).where(Incident.kind == "camera_signal_lost")
        )
    ).scalars().all()
    assert len(incs) == 2
