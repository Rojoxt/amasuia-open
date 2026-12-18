"""Fixes de auditoría — P1: el escalamiento cloud del incidente despacha
alerta al owner (antes solo audit_log); P2: un job que falla a mitad no
arrastra trabajo parcial al commit (detections duplicadas en retry)."""

import base64

from sqlalchemy import select

from app.domains.vigilancia.models import (
    Alert,
    Detection,
    Incident,
    MediaJob,
)
from app.worker import process_job

PNG_1PX = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk"
    "+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)


async def _mk_detect_job(db, citizen, monkeypatch) -> tuple[MediaJob, int, int]:
    """Incidente low con evento+snapshot y un detect job queued.
    Devuelve (job, event_id, incident_id). Detector mockeado: una
    persona con score alto."""
    from tests.test_spec_c_deteccion import _mk_incident_low  # noqa
    from app.domains.vigilancia.models import Event
    from app.core import detector, models_registry

    ev_id, inc_id = await _mk_incident_low(db, citizen)
    ev = await db.get(Event, ev_id)
    ev.snapshot_key = "snapshots/test.png"
    ev.media_purged_at = None
    await db.commit()

    # storage fake en memoria

    class _MemStorage:
        async def get(self, key):
            return PNG_1PX

        async def put(self, prefix, data, ext):
            return f"{prefix}/x.{ext}"

    monkeypatch.setattr(
        "app.worker.get_storage", lambda: _MemStorage()
    )

    class _FakeDet:
        def infer(self, data):
            return [
                {"cls": "person", "score": 0.91, "bbox": [0.1, 0.1, 0.2, 0.2]},
                {"cls": "tv", "score": 0.8, "bbox": [0.5, 0.5, 0.1, 0.1]},
            ]

    monkeypatch.setattr(detector, "get_detector", lambda *a, **k: _FakeDet())

    async def _ensure(name):
        return "/tmp/fake.onnx"

    async def _version(name):
        return "v-test"

    monkeypatch.setattr(models_registry, "ensure_model", _ensure)
    monkeypatch.setattr(models_registry, "model_version", _version)
    from app.config import settings

    monkeypatch.setattr(settings, "detect_model", "yolov8n")
    monkeypatch.setattr(settings, "detect_confidence", 0.25)

    # sin contact_phone ni push tokens el dispatch no genera filas
    # (nada a lo que enviar) — el fixture necesita un destino real
    inc_obj = await db.get(Incident, inc_id)
    from app.domains.vigilancia.models import Site

    site = await db.get(Site, inc_obj.site_id)
    site.contact_phone = "+51999000000"
    job = MediaJob(
        event_id=ev_id, kind="detect", status="queued", model_version="v-test"
    )
    db.add(job)
    await db.commit()
    return job, ev_id, inc_id


async def test_p1_escalamiento_cloud_despacha_alerta(citizen, db, monkeypatch):
    """P1: el incidente low escala a high por person+tv cloud → la
    alerta al owner se despacha (antes solo quedaba en audit_log)."""
    job, ev_id, inc_id = await _mk_detect_job(db, citizen, monkeypatch)
    ok = await process_job(db, job)
    assert ok is True
    await db.refresh(job)
    assert job.status == "done"
    assert (job.result or {}).get("escalated") is True
    inc = await db.get(Incident, inc_id)
    assert inc.severity == "high"
    alerts = (
        (await db.execute(select(Alert).where(Alert.incident_id == inc_id)))
        .scalars()
        .all()
    )
    assert alerts, "P1: el escalamiento cloud no despachó alerta al owner"


async def test_p1_sin_escalamiento_no_alerta(citizen, db, monkeypatch):
    """Si el incidente ya estaba en high, no hay transición → no alerta."""
    job, ev_id, inc_id = await _mk_detect_job(db, citizen, monkeypatch)
    inc = await db.get(Incident, inc_id)
    inc.severity = "high"
    await db.commit()
    await process_job(db, job)
    alerts = (
        (await db.execute(select(Alert).where(Alert.incident_id == inc_id)))
        .scalars()
        .all()
    )
    assert not alerts


async def test_p2_fallo_a_mitad_no_arrastra_detections(citizen, db, monkeypatch):
    """P2: el detector inserta rows y luego algo falla → el rollback
    descarta las detections parciales; el retry no las duplica."""
    from app import worker as w

    job, ev_id, inc_id = await _mk_detect_job(db, citizen, monkeypatch)

    # sabotear el feedback: falla DESPUÉS de que _detect insertó rows
    orig_feedback = w._feedback_incident
    state = {"fail": True}

    async def flaky_feedback(db_, ev, classes):
        if state["fail"]:
            raise RuntimeError("fallo simulado post-insert")
        return await orig_feedback(db_, ev, classes)

    monkeypatch.setattr(w, "_feedback_incident", flaky_feedback)

    await process_job(db, job)
    await db.refresh(job)
    assert job.status == "queued", "el job debe reencolarse para retry"
    n = (
        await db.execute(
            select(Detection).where(Detection.event_id == ev_id)
        )
    ).scalars().all()
    assert len(n) == 0, f"P2: quedaron {len(n)} detections parciales tras rollback"

    # retry sin el fallo → exactamente un set de detections, no duplicado
    state["fail"] = False
    await process_job(db, job)
    await db.refresh(job)
    assert job.status == "done"
    n = (
        await db.execute(
            select(Detection).where(Detection.event_id == ev_id)
        )
    ).scalars().all()
    assert len(n) == 2, f"esperaba 2 detections (person+tv), hay {len(n)}"
    clses = sorted(d.cls for d in n)
    assert clses == ["person", "tv"]
