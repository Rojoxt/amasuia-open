"""T61/T64/T67 + retención: detections, manifiesto firmado, redact,
purge por plan."""

import base64
import io
import os

from sqlalchemy import select

ADMIN = {"X-Admin-API-Key": "dev-admin-key-amasuia-local-32chars"}
INGEST = "dev-ingest-key-amasuia-local-32ch"


def _jpeg_bytes(seed: int = 7) -> bytes:
    """JPEG sintético con textura (determinista)."""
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


# ── T61: job detect ────────────────────────────────────────────────


async def test_detect_job_inserta_detections(citizen, client, db, monkeypatch):
    """El processor detect persiste filas Detection normalizadas con
    bbox 0..1 — stub del ONNX para no cargar modelo real en tests."""
    from app.core import detector
    from app.database import SessionLocal
    from app.domains.vigilancia.models import Detection, Event, MediaJob
    from app.worker import _detect

    _, camera_id, headers = await _rig(citizen)
    await _ingest_snapshot(client, headers, camera_id, "2026-10-20T01:00:00+00:00")
    ev = (
        await db.execute(select(Event).where(Event.camera_id == camera_id))
    ).scalars().one()

    class _Stub:
        def infer(self, data):
            return [
                {"cls": "person", "score": 0.91, "bbox": [0.1, 0.2, 0.3, 0.8]},
                {"cls": "car", "score": 0.77, "bbox": [0.5, 0.5, 0.9, 0.9]},
            ]

    monkeypatch.setattr(detector, "get_detector", lambda *a, **k: _Stub())
    from app.config import settings

    monkeypatch.setattr(settings, "detect_model", "detect-snapshot")
    monkeypatch.setattr(settings, "detect_confidence", 0.25)
    # ensure_model no debe tocar storage en el test
    from app.core import models_registry

    async def _fake_ensure(name):
        return "fake.onnx"

    async def _fake_version(name):
        return "detect-snapshot@test"

    monkeypatch.setattr(models_registry, "ensure_model", _fake_ensure)
    monkeypatch.setattr(models_registry, "model_version", _fake_version)

    job = MediaJob(event_id=ev.id, kind="detect", model_version="-")
    db.add(job)
    await db.commit()

    async with SessionLocal() as db2:
        j2 = await db2.get(MediaJob, job.id)
        result = await _detect(db2, j2)
        await db2.commit()

    assert result["detections"] == 2
    assert result["by_class"] == {"person": 1, "car": 1}
    rows = (
        await db.execute(
            select(Detection).where(Detection.event_id == ev.id)
        )
    ).scalars().all()
    assert len(rows) == 2
    assert {r.cls for r in rows} == {"person", "car"}
    assert all(0 <= v <= 1 for r in rows for v in r.bbox)
    assert rows[0].model_version == "detect-snapshot@test"


async def test_detect_duplicado_se_marca_superseded(
    citizen, client, db, monkeypatch
):
    """Un job detect encolado con versión placeholder cuando ya existe
    uno done con la versión real del manifiesto NO debe re-correr
    inferencia ni chocar con uq_media_job al finalizar — queda done
    con `superseded_by`."""
    from app.core import models_registry
    from app.database import SessionLocal
    from app.domains.vigilancia.models import Event, MediaJob
    from app.worker import _detect

    _, camera_id, headers = await _rig(citizen)
    await _ingest_snapshot(client, headers, camera_id, "2026-10-20T01:00:00+00:00")
    ev = (
        await db.execute(select(Event).where(Event.camera_id == camera_id))
    ).scalars().one()

    db.add(
        MediaJob(
            event_id=ev.id,
            kind="detect",
            model_version="detect-snapshot@test",
            status="done",
        )
    )
    dup = MediaJob(event_id=ev.id, kind="detect", model_version="-")
    db.add(dup)
    await db.commit()

    from app.config import settings

    monkeypatch.setattr(settings, "detect_model", "detect-snapshot")

    async def _fake_version(name):
        return "detect-snapshot@test"

    async def _boom(name):
        raise AssertionError("no debió descargar el modelo")

    monkeypatch.setattr(models_registry, "model_version", _fake_version)
    monkeypatch.setattr(models_registry, "ensure_model", _boom)

    async with SessionLocal() as db2:
        j2 = await db2.get(MediaJob, dup.id)
        result = await _detect(db2, j2)
        j2.status = "done"
        await db2.commit()

    assert result["detections"] == 0
    assert result["superseded_by"]
    await db.refresh(dup)
    assert dup.model_version == "-"  # intacto — sin choque uq_media_job


async def test_detect_enqueued_en_ingest_con_modelo(
    citizen, client, db, monkeypatch
):
    """Con DETECT_MODEL configurado y manifiesto disponible, el ingest
    encola un job detect por evento con snapshot."""
    from app.config import settings
    from app.core import models_registry
    from app.domains.vigilancia.models import MediaJob

    monkeypatch.setattr(settings, "detect_model", "detect-snapshot")
    monkeypatch.setattr(settings, "detect_confidence", 0.25)

    async def _fake_version(name):
        return "detect-snapshot@test1"

    monkeypatch.setattr(models_registry, "model_version", _fake_version)

    _, camera_id, headers = await _rig(citizen)
    await _ingest_snapshot(
        client, headers, camera_id, "2026-10-20T02:00:00+00:00"
    )
    jobs = (
        await db.execute(
            select(MediaJob).where(MediaJob.kind == "detect")
        )
    ).scalars().all()
    assert len(jobs) == 1
    assert jobs[0].model_version == "detect-snapshot@test1"


async def test_detect_no_se_encola_sin_modelo(citizen, client, db, monkeypatch):
    """Sin DETECT_MODEL el ingest no genera jobs detect."""
    from app.config import settings
    from app.domains.vigilancia.models import MediaJob

    monkeypatch.setattr(settings, "detect_model", "")
    _, camera_id, headers = await _rig(citizen)
    await _ingest_snapshot(
        client, headers, camera_id, "2026-10-20T03:00:00+00:00"
    )
    assert (
        await db.execute(
            select(MediaJob).where(MediaJob.kind == "detect")
        )
    ).scalars().all() == []


# ── T64: manifiesto firmado ───────────────────────────────────────


def test_manifest_firma_y_rechaza_tampering(tmp_path, monkeypatch):
    """load_manifest verifica la firma Ed25519; un yaml alterado se
    rechaza aunque el archivo exista."""
    import asyncio

    import yaml
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
    )

    from app.config import settings
    from app.core import models_registry

    sk = Ed25519PrivateKey.generate()
    pub = sk.public_key().public_bytes_raw().hex()

    yaml_path = tmp_path / "models.yaml"
    body = yaml.safe_dump(
        {
            "version": "t1",
            "models": {
                "detect-snapshot": {"file": "m.onnx", "sha256": "ab" * 32}
            },
        }
    )
    yaml_path.write_text(body)
    (tmp_path / "models.yaml.sig").write_text(sk.sign(body.encode()).hex())

    monkeypatch.setattr(settings, "models_manifest_path", str(yaml_path))
    monkeypatch.setattr(settings, "models_pubkey", pub)
    monkeypatch.setattr(models_registry, "_manifest_cache", None)

    m = asyncio.run(models_registry.load_manifest())
    assert m["models"]["detect-snapshot"]["file"] == "m.onnx"
    assert m["signature"]

    # Manifiesto adulterado → rechazado
    yaml_path.write_text(body.replace("m.onnx", "evil.onnx"))
    monkeypatch.setattr(models_registry, "_manifest_cache", None)
    assert asyncio.run(models_registry.load_manifest()) is None


# ── T67: redact ────────────────────────────────────────────────────


async def test_redact_difumina_boxes(citizen, client, db):
    """El processor redact escribe redacted/ev{id}.jpg con las cajas
    de person/placa difuminadas."""
    from app.core.storage import get_storage
    from app.database import SessionLocal
    from app.domains.vigilancia.models import Detection, Event, MediaJob
    from app.worker import _redact

    _, camera_id, headers = await _rig(citizen)
    await _ingest_snapshot(
        client, headers, camera_id, "2026-10-20T04:00:00+00:00"
    )
    ev = (
        await db.execute(select(Event).where(Event.camera_id == camera_id))
    ).scalars().one()
    db.add(
        Detection(
            event_id=ev.id,
            model_version="t",
            cls="person",
            score=0.9,
            bbox=[0.1, 0.1, 0.4, 0.9],
        )
    )
    db.add(
        Detection(
            event_id=ev.id,
            model_version="t",
            cls="car",
            score=0.8,
            bbox=[0.5, 0.4, 0.9, 0.9],
        )
    )
    job = MediaJob(event_id=ev.id, kind="redact", model_version="-")
    db.add(job)
    await db.commit()

    async with SessionLocal() as db2:
        j2 = await db2.get(MediaJob, job.id)
        result = await _redact(db2, j2)
        await db2.commit()

    assert result["redacted_key"] == f"redacted/ev{ev.id}.jpg"
    assert result["boxes"] == 2  # person completa + banda placa del car
    data = await get_storage().get(result["redacted_key"])
    assert data is not None and data[:2] == b"\xff\xd8"
    assert len(data) != len(_jpeg_bytes())  # imagen transformada


def test_blur_boxes_valida_regiones():
    from app.core import imaging

    out = imaging.blur_boxes(_jpeg_bytes(), [[0.0, 0.0, 0.5, 0.5]])
    assert out and out[:2] == b"\xff\xd8"
    # caja degenerada no rompe
    assert imaging.blur_boxes(_jpeg_bytes(), [[0.5, 0.5, 0.5, 0.5]])
    assert imaging.blur_boxes(b"no-jpeg", [[0, 0, 1, 1]]) is None


# ── Retención por plan ────────────────────────────────────────────


async def test_retention_purga_evento_viejo(citizen, client, db):
    """Evento con media más viejo que la retención del plan pierde sus
    binarios pero conserva fila + chain_hash."""
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import update

    from app.core.storage import get_storage
    from app.domains.vigilancia.models import Event
    from app.worker import sweep_retention

    _, camera_id, headers = await _rig(citizen)
    await _ingest_snapshot(
        client, headers, camera_id, "2026-09-01T00:00:00+00:00"
    )
    ev = (
        await db.execute(select(Event).where(Event.camera_id == camera_id))
    ).scalars().one()
    snap_key = ev.snapshot_key
    chain = ev.chain_hash
    # El ingest abrió un incidente — cerrarlo primero: la evidencia de
    # un caso abierto jamás expira por plan.
    from app.domains.vigilancia.models import Incident

    await db.execute(
        update(Incident).values(status="resolved")
    )
    # Envejecer el evento por encima de la retención 'vecino' (30d)
    await db.execute(
        update(Event)
        .where(Event.id == ev.id)
        .values(ts=datetime.now(UTC) - timedelta(days=45))
    )
    await db.commit()

    assert await sweep_retention() == 1
    await db.refresh(ev)
    assert ev.media_purged_at is not None
    assert ev.snapshot_key == snap_key  # la referencia/ledger queda
    assert ev.chain_hash == chain
    assert await get_storage().get(snap_key) is None


async def test_retention_respeta_incidente_abierto(citizen, client, db):
    """La evidencia de un incidente abierto no expira por plan."""
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import update

    from app.core.storage import get_storage
    from app.domains.vigilancia.models import Event
    from app.worker import sweep_retention

    _, camera_id, headers = await _rig(citizen)
    await _ingest_snapshot(
        client, headers, camera_id, "2026-09-01T01:00:00+00:00"
    )
    ev = (
        await db.execute(select(Event).where(Event.camera_id == camera_id))
    ).scalars().one()
    await db.execute(
        update(Event)
        .where(Event.id == ev.id)
        .values(ts=datetime.now(UTC) - timedelta(days=45))
    )
    await db.commit()

    assert await sweep_retention() == 0  # incident abierto → no purga
    await db.refresh(ev)
    assert ev.media_purged_at is None
    assert await get_storage().get(ev.snapshot_key) is not None


async def test_retention_legal_hold_delivery_activa(citizen, client, db):
    """Legal hold: la media de un evento entregado a la autoridad con
    enlace vigente no se purga aunque el plan ya venza — la URL
    entregada debe seguir descargando. Al revocarla, expira normal."""
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import update

    from app.core.storage import get_storage
    from app.domains.vigilancia.media import new_delivery
    from app.domains.vigilancia.models import Event, Incident
    from app.worker import sweep_retention

    _, camera_id, headers = await _rig(citizen)
    await _ingest_snapshot(
        client, headers, camera_id, "2026-09-01T02:00:00+00:00"
    )
    ev = (
        await db.execute(select(Event).where(Event.camera_id == camera_id))
    ).scalars().one()
    await db.execute(update(Incident).values(status="resolved"))
    await db.execute(
        update(Event)
        .where(Event.id == ev.id)
        .values(ts=datetime.now(UTC) - timedelta(days=45))
    )
    delivery, _ = await new_delivery(
        incident_id=None,
        event_id=ev.id,
        kind="snapshot",
        storage_key=ev.snapshot_key,
        media_type="image/jpeg",
        issued_by="fiscalia-1",
        ttl_s=86400,
    )
    db.add(delivery)
    await db.commit()

    assert await sweep_retention() == 0  # delivery vigente → hold
    await db.refresh(ev)
    assert ev.media_purged_at is None

    # Revocada la entrega, la retención vuelve a aplicar
    delivery.revoked_at = datetime.now(UTC)
    await db.commit()
    assert await sweep_retention() == 1
    await db.refresh(ev)
    assert ev.media_purged_at is not None
    assert await get_storage().get(ev.snapshot_key) is None


# ── T66: métricas de evaluación ───────────────────────────────────


def test_compute_metrics_precision_recall():
    sys_path_backup = list(__import__("sys").path)
    __import__("sys").path.insert(
        0,
        os.path.join(os.path.dirname(__file__), "..", "scripts"),
    )
    try:
        from eval_detector import compute_metrics
    finally:
        __import__("sys").path[:] = sys_path_backup

    truths = {
        "a": [{"cls": "person", "bbox": [0, 0, 10, 10]}],
        "b": [{"cls": "person", "bbox": [0, 0, 10, 10]}],
    }
    preds = {
        "a": [{"cls": "person", "score": 0.9, "bbox": [1, 1, 9, 9]}],  # TP
        "b": [
            {"cls": "person", "score": 0.9, "bbox": [50, 50, 60, 60]},  # FP
        ],
    }
    m = compute_metrics(preds, truths, iou_thr=0.5)
    per = m["per_class"]["person"]
    assert per["tp"] == 1 and per["fp"] == 1 and per["fn"] == 1
    assert per["precision"] == 0.5
    assert per["recall"] == 0.5
    assert m["totals"]["fp"] == 1


# ── T67: derivado en exposición pública y share ───────────────────


async def _camara_publica(citizen, db, camera_id):
    """Marca la cámara como pública (opt-in del owner) directo en DB."""
    from sqlalchemy import update

    from app.domains.vigilancia.models import Camera

    await db.execute(
        update(Camera)
        .where(Camera.id == camera_id)
        .values(is_public=True, status="active")
    )
    await db.commit()


async def test_public_snapshot_prefiere_redacted(citizen, client, db):
    """Con derivado redactado, el endpoint público sirve la copia
    difuminada (X-Redacted: true) — nunca el original con caras."""
    from app.core.storage import get_storage
    from app.domains.vigilancia.models import Event, MediaJob

    _, camera_id, headers = await _rig(citizen)
    await _camara_publica(citizen, db, camera_id)
    await _ingest_snapshot(
        client, headers, camera_id, "2026-10-20T05:00:00+00:00"
    )
    ev = (
        await db.execute(select(Event).where(Event.camera_id == camera_id))
    ).scalars().one()

    # Sin redact aún → sirve el raw con flag
    r = await client.get(f"/vigilancia/public/cameras/{camera_id}/snapshot/")
    assert r.status_code == 200
    assert r.headers["x-redacted"] == "false"
    assert r.content == _jpeg_bytes()

    # Simular el derivado del worker
    blurred = b"\xff\xd8blurred-derivative"
    await get_storage().put_at(f"redacted/ev{ev.id}.jpg", blurred)
    db.add(
        MediaJob(
            event_id=ev.id, kind="redact",
            status="done", model_version="-",
        )
    )
    await db.commit()

    r = await client.get(f"/vigilancia/public/cameras/{camera_id}/snapshot/")
    assert r.status_code == 200
    assert r.headers["x-redacted"] == "true"
    assert r.content == blurred


async def test_share_incluye_link_redacted(citizen, client, db):
    """El share de incidente agrega link redacted cuando el
    evento tiene derivado — el tercero recibe ambas versiones."""
    from app.core.storage import get_storage
    from app.domains.vigilancia.models import Event, Incident, MediaJob

    _, camera_id, headers = await _rig(citizen)
    await _ingest_snapshot(
        client, headers, camera_id, "2026-10-20T06:00:00+00:00"
    )
    ev = (
        await db.execute(select(Event).where(Event.camera_id == camera_id))
    ).scalars().one()
    inc = (await db.execute(select(Incident))).scalars().one()

    blurred = b"\xff\xd8blurred-share"
    await get_storage().put_at(f"redacted/ev{ev.id}.jpg", blurred)
    db.add(
        MediaJob(
            event_id=ev.id, kind="redact",
            status="done", model_version="-",
        )
    )
    await db.commit()

    r = await citizen.post(
        f"/vigilancia/incidents/{inc.id}/share/", json={"ttl_s": 3600}
    )
    assert r.status_code == 200, r.text
    kinds = {link["kind"] for link in r.json()["links"]}
    assert "snapshot" in kinds
    assert "redacted" in kinds

    # El link redacted entrega la copia difuminada, no el original
    red_link = next(
        link for link in r.json()["links"] if link["kind"] == "redacted"
    )
    path = red_link["url"].split("/vigilancia/", 1)[1]
    r = await client.get(f"/vigilancia/{path}")
    assert r.status_code == 200
    assert r.content == blurred


async def test_share_sin_redact_no_agrega_link(citizen, client, db):
    """Sin job redact done, el share solo entrega original + clip."""
    from app.domains.vigilancia.models import Incident

    _, camera_id, headers = await _rig(citizen)
    await _ingest_snapshot(
        client, headers, camera_id, "2026-10-20T07:00:00+00:00"
    )
    inc = (await db.execute(select(Incident))).scalars().one()
    r = await citizen.post(
        f"/vigilancia/incidents/{inc.id}/share/", json={"ttl_s": 3600}
    )
    assert r.status_code == 200, r.text
    kinds = {link["kind"] for link in r.json()["links"]}
    assert kinds == {"snapshot"}


async def test_detect_skips_encrypted_snapshot(citizen, client, db, monkeypatch):
    """T34/E2E: snapshot ciphertext (enc_scheme) → el job detect se
    marca done con skipped, sin tocar storage ni el detector — el
    cloud nunca infiere sobre plaintext (la detección corre en edge)."""
    from app.core import detector
    from app.database import SessionLocal
    from app.domains.vigilancia.models import Detection, Event, MediaJob
    from app.worker import _detect

    _, camera_id, headers = await _rig(citizen)
    await _ingest_snapshot(client, headers, camera_id, "2026-10-20T02:00:00+00:00")
    ev = (
        await db.execute(select(Event).where(Event.camera_id == camera_id))
    ).scalars().one()
    ev.enc_scheme = "sealed-box"
    await db.commit()

    def _boom(*a, **k):
        raise AssertionError("no debe cargar el detector en snapshot cifrado")

    monkeypatch.setattr(detector, "get_detector", _boom)
    from app.config import settings

    monkeypatch.setattr(settings, "detect_model", "detect-snapshot")

    job = MediaJob(event_id=ev.id, kind="detect", model_version="-")
    db.add(job)
    await db.commit()

    async with SessionLocal() as db2:
        j2 = await db2.get(MediaJob, job.id)
        result = await _detect(db2, j2)

    assert result == {"detections": 0, "skipped": "snapshot cifrado (E2E)"}
    rows = (
        await db.execute(
            select(Detection).where(Detection.event_id == ev.id)
        )
    ).scalars().all()
    assert rows == []
