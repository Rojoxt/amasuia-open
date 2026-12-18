"""Confiabilidad: claim atómico de jobs, recuperación de running
huérfanos, auto-cierre de incidentes, consistencia DB↔storage,
fallback dual-read y jitter de coordenadas públicas."""

from datetime import UTC, datetime, timedelta

INGEST = "dev-ingest-key-amasuia-local-32ch"


async def _rig(citizen):
    """site+agent+cámara; devuelve (site_id, camera_id, headers)."""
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
    return site_id, camera_id, headers


async def _mk_job(db, site_id, camera_id, status="queued", started_at=None):
    """Job sobre un Event real — media_jobs.event_id es FK requerida y
    la uq (event_id, kind, model_version) exige un evento por job."""
    from app.domains.vigilancia.models import Event, MediaJob

    ev = Event(
        camera_id=camera_id,
        site_id=site_id,
        ts=datetime.now(UTC),
        source="ivs",
    )
    db.add(ev)
    await db.flush()
    job = MediaJob(
        event_id=ev.id,
        kind="probe",
        status=status,
        started_at=started_at,
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)
    return job


async def test_atomic_claim_single_winner(citizen, db, monkeypatch):
    """Dos consumers reclamando el mismo job — solo uno gana."""
    site_id, camera_id, _ = await _rig(citizen)
    job = await _mk_job(db, site_id, camera_id)

    async def _ok(db_, job_):
        return {"ok": True}

    import app.worker

    monkeypatch.setitem(app.worker.PROCESSORS, "probe", _ok)

    from app.database import SessionLocal
    from app.domains.vigilancia.models import MediaJob
    from app.worker import process_job

    results = []
    for _ in range(2):
        async with SessionLocal() as s:
            j = await s.get(MediaJob, job.id)
            results.append(await process_job(s, j))
    assert results.count(True) == 1
    assert results.count(False) == 1
    await db.refresh(job)
    assert job.status == "done"


async def test_stale_running_recovered(citizen, db):
    """Un worker muerto a mitad deja 'running' — el sweep lo reencola."""
    site_id, camera_id, _ = await _rig(citizen)
    stale = await _mk_job(
        db,
        site_id,
        camera_id,
        status="running",
        started_at=datetime.now(UTC) - timedelta(minutes=30),
    )
    fresh = await _mk_job(
        db,
        site_id,
        camera_id,
        status="running",
        started_at=datetime.now(UTC),
    )

    from app.worker import sweep_stale_running

    assert await sweep_stale_running() == 1
    await db.refresh(stale)
    await db.refresh(fresh)
    assert stale.status == "queued"
    assert fresh.status == "running"


async def test_autoclose_expires_stale(citizen, db):
    """Incidente sin actividad expira; reciente y asignado sobrevive."""
    site_id, camera_id, _ = await _rig(citizen)

    from app.domains.vigilancia.models import Incident

    old = Incident(
        site_id=site_id,
        kind="intrusion",
        severity="low",
        status="open",
        opened_at=datetime.now(UTC) - timedelta(hours=5),
    )
    recent = Incident(
        site_id=site_id,
        kind="intrusion",
        severity="low",
        status="open",
        opened_at=datetime.now(UTC) - timedelta(minutes=30),
    )
    # high con 5h: umbral 24h — no debe expirar al barrido low/med
    high = Incident(
        site_id=site_id,
        kind="armed_intrusion",
        severity="high",
        status="open",
        opened_at=datetime.now(UTC) - timedelta(hours=5),
    )
    db.add_all([old, recent, high])
    await db.commit()

    from app.worker import sweep_autoclose_incidents

    assert await sweep_autoclose_incidents() == 1
    for i in (old, recent, high):
        await db.refresh(i)
    assert old.status == "expired"
    assert old.resolved_at is not None
    assert recent.status == "open"
    assert high.status == "open"


async def test_consistency_marks_and_heals(citizen, db, tmp_path, monkeypatch):
    """Sweep marca media_missing_at en key ausente y limpia al reaparecer."""
    from app.config import settings

    monkeypatch.setattr(settings, "evidence_storage_dir", str(tmp_path))
    monkeypatch.setattr(settings, "s3_endpoint_url", "")
    site_id, camera_id, _ = await _rig(citizen)

    from app.domains.vigilancia.models import Event

    ev = Event(
        camera_id=camera_id,
        site_id=site_id,
        ts=datetime.now(UTC),
        source="ivs",
        snapshot_key="snapshots/noexiste.jpg",
    )
    db.add(ev)
    await db.commit()

    from app.worker import sweep_storage_consistency

    out = await sweep_storage_consistency()
    assert (ev.id, "snapshots/noexiste.jpg") in out["missing"]
    await db.refresh(ev)
    assert ev.media_missing_at is not None

    # El objeto reaparece (backfill, volumen recuperado) → la marca se limpia.
    p = tmp_path / "snapshots"
    p.mkdir(parents=True)
    (p / "noexiste.jpg").write_bytes(b"jpeg")
    out = await sweep_storage_consistency()
    assert out["missing"] == []
    await db.refresh(ev)
    assert ev.media_missing_at is None


async def test_purged_events_not_flagged(citizen, db, tmp_path, monkeypatch):
    """La retención conserva la key al purgar — no es 'missing', es política."""
    from app.config import settings

    monkeypatch.setattr(settings, "evidence_storage_dir", str(tmp_path))
    monkeypatch.setattr(settings, "s3_endpoint_url", "")
    site_id, camera_id, _ = await _rig(citizen)

    from app.domains.vigilancia.models import Event

    ev = Event(
        camera_id=camera_id,
        site_id=site_id,
        ts=datetime.now(UTC),
        source="ivs",
        snapshot_key="snapshots/purgado.jpg",
        media_purged_at=datetime.now(UTC),
    )
    db.add(ev)
    await db.commit()

    from app.worker import sweep_storage_consistency

    out = await sweep_storage_consistency()
    assert out["missing"] == []
    await db.refresh(ev)
    assert ev.media_missing_at is None


async def test_dual_read_fallback_to_local(citizen, tmp_path, monkeypatch):
    """Con S3 configurado pero objeto solo en disco — get() debe encontrarlo."""
    from app.config import settings
    from app.core.storage import Storage

    monkeypatch.setattr(settings, "evidence_storage_dir", str(tmp_path))
    monkeypatch.setattr(settings, "s3_endpoint_url", "https://s3.fake")

    async def _no_s3(self, key):
        return None

    monkeypatch.setattr(Storage, "_get_s3", _no_s3)
    (tmp_path / "snapshots").mkdir()
    (tmp_path / "snapshots" / "solo-local.jpg").write_bytes(b"data")
    st = Storage()
    assert await st.get("snapshots/solo-local.jpg") == b"data"
    assert await st.get("snapshots/nada.jpg") is None


async def test_public_cameras_jitter(citizen, client, db):
    """/public/cameras/ expone posición ofuscada: != exacta, estable y acotada."""
    site_id, camera_id, _ = await _rig(citizen)

    from geoalchemy2.shape import from_shape
    from shapely.geometry import Point

    from app.domains.vigilancia.models import Camera

    cam = await db.get(Camera, camera_id)
    cam.is_public = True
    cam.geom = from_shape(Point(-77.0, -12.0), srid=4326)
    await db.commit()

    r1 = await client.get("/vigilancia/public/cameras/")
    r2 = await client.get("/vigilancia/public/cameras/")
    assert r1.status_code == 200
    cams = [c for c in r1.json() if c["id"] == camera_id]
    assert len(cams) == 1
    lon, lat = cams[0]["geom"]["coordinates"]
    # no exacta
    assert (lon, lat) != (-77.0, -12.0)
    # determinística entre requests
    assert cams[0]["geom"] == [c for c in r2.json() if c["id"] == camera_id][0]["geom"]
    # acotada al radio de ofuscación (~220 m)
    assert abs(lon - (-77.0)) <= 0.001
    assert abs(lat - (-12.0)) <= 0.001


async def test_ingest_dedup_after_commit(citizen, client, db):
    """El batch marca dedup post-commit: reintento del edge → deduped,
    y la key en Redis solo existe para eventos efectivamente grabados."""
    _, camera_id, headers = await _rig(citizen)
    body = {
        "events": [
            {
                "camera_id": camera_id,
                "ts": "2026-10-15T20:00:00+00:00",
                "source": "ivs",
            }
        ]
    }
    r1 = await client.post("/vigilancia/ingest/events/", headers=headers, json=body)
    assert r1.status_code == 200
    assert r1.json()["statuses"] == ["accepted"]

    from app.core.cache import get_redis

    key = f"amasuia:ev:{camera_id}:2026-10-15T20:00:00+00:00:"
    assert await get_redis().exists(key)

    r2 = await client.post("/vigilancia/ingest/events/", headers=headers, json=body)
    assert r2.json()["statuses"] == ["deduped"]

    # dos copias del mismo evento en UN batch → 1 accepted + 1 deduped
    body2 = {
        "events": [
            {
                "camera_id": camera_id,
                "ts": "2026-10-15T21:00:00+00:00",
                "source": "ivs",
            },
            {
                "camera_id": camera_id,
                "ts": "2026-10-15T21:00:00+00:00",
                "source": "ivs",
            },
        ]
    }
    r3 = await client.post("/vigilancia/ingest/events/", headers=headers, json=body2)
    assert r3.json()["statuses"] == ["accepted", "deduped"]
