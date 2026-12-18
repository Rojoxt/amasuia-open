"""Spec GEO-IA C — detección más robusta.

C1: co-ocurrencia en ingest — person+contenedor → high; arma → critical.
C2: feedback loop del detector cloud — las detecciones de segunda
    pasada escalan el incidente ligado (prod: cloud ve person×943 vs
    39 del edge nano; sin este loop esa señal se archivaba sin efecto).
C0 espejo: allowlist server-side — vase/surfboard/bottle no se persisten.
"""

from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from app.domains.vigilancia.models import AuditLog, Incident, IncidentEvent
from app.domains.vigilancia.service import cooccurrence_boost

INGEST = "dev-ingest-key-amasuia-local-32ch"
ADMIN = {"X-Admin-API-Key": "dev-admin-key-amasuia-local-32chars"}

pytestmark = pytest.mark.asyncio


async def _site_and_camera(citizen):
    r = await citizen.post(
        "/vigilancia/sites/",
        json={"name": "Casa C", "type": "home", "lat": -12.05, "lon": -77.04},
    )
    site_id = r.json()["id"]
    r = await citizen.post(
        f"/vigilancia/agents/register/?site_id={site_id}", json={"kind": "box"}
    )
    device_key = r.json()["device_key"]
    r = await citizen.post(
        f"/vigilancia/cameras/?site_id={site_id}",
        json={"name": "Cam C", "has_audio": False},
    )
    return r.json()["id"], {"X-Ingest-Key": INGEST, "X-Device-Key": device_key}


# ---------- cooccurrence_boost (unidad) ----------


def test_boost_arma_es_critical():
    assert cooccurrence_boost({"person", "knife"}) == "critical"
    assert cooccurrence_boost({"gun"}) == "critical"


def test_boost_person_mas_contenedor_es_high():
    assert cooccurrence_boost({"person", "tv"}) == "high"
    assert cooccurrence_boost({"person", "suitcase"}) == "high"
    assert cooccurrence_boost({"person", "backpack"}) == "high"


def test_boost_person_sola_no_eleva():
    assert cooccurrence_boost({"person"}) is None
    assert cooccurrence_boost({"tv"}) is None
    assert cooccurrence_boost({"car"}) is None
    assert cooccurrence_boost(set()) is None


# ---------- C1 en ingest ----------


async def test_ingest_person_mas_tv_incidente_high(citizen):
    camera_id, headers = await _site_and_camera(citizen)
    ev = {
        "camera_id": camera_id,
        "ts": datetime.now(UTC).isoformat(),
        "source": "ivs",
        "objects": [
            {"class": "person", "score": 0.8},
            {"class": "tv", "score": 0.6},
        ],
        "signature_sha256": "d" * 64,
    }
    r = await citizen.post(
        "/vigilancia/ingest/events/", json={"events": [ev]}, headers=headers
    )
    assert r.status_code == 200
    r = await citizen.get("/vigilancia/incidents/", headers=ADMIN)
    assert r.json()[0]["severity"] == "high"


async def test_ingest_motion_vacio_no_eleva(citizen):
    camera_id, headers = await _site_and_camera(citizen)
    ev = {
        "camera_id": camera_id,
        "ts": datetime.now(UTC).isoformat(),
        "source": "motion",
        "objects": [],
        "signature_sha256": "d" * 64,
    }
    r = await citizen.post(
        "/vigilancia/ingest/events/", json={"events": [ev]}, headers=headers
    )
    assert r.status_code == 200
    r = await citizen.get("/vigilancia/incidents/", headers=ADMIN)
    assert r.json()[0]["severity"] != "high"


# ---------- C2 feedback loop del worker ----------


async def _mk_incident_low(db, citizen) -> tuple[int, int]:
    """Evento + incidente low ligados; devuelve (event_id, incident_id)."""
    camera_id, headers = await _site_and_camera(citizen)
    ev = {
        "camera_id": camera_id,
        "ts": datetime.now(UTC).isoformat(),
        "source": "motion",
        "objects": [],
        "signature_sha256": "d" * 64,
    }
    await citizen.post(
        "/vigilancia/ingest/events/", json={"events": [ev]}, headers=headers
    )
    inc = (
        await db.execute(select(Incident).order_by(Incident.id.desc()))
    ).scalars().first()
    ev_id = (
        await db.execute(
            select(IncidentEvent.event_id).where(
                IncidentEvent.incident_id == inc.id
            )
        )
    ).scalar_one()
    return ev_id, inc.id


async def test_feedback_escala_incidente_por_cloud(citizen, db):
    """El incidente nació 'low' de un motion vacío; la segunda pasada
    cloud detecta person+tv → escala a high con audit trail."""
    from app.domains.vigilancia.models import Event
    from app.worker import _feedback_incident

    ev_id, inc_id = await _mk_incident_low(db, citizen)
    ev = await db.get(Event, ev_id)
    inc = await db.get(Incident, inc_id)
    before = inc.severity

    escalated = await _feedback_incident(db, ev, {"person", "tv"})
    assert escalated is True
    # el worker commitea tras cada job; acá el flush emula ese commit
    # (refresh sin flush relee el valor viejo y enmascara la mutación)
    await db.flush()
    await db.refresh(inc)
    assert inc.severity == "high"
    assert _sev_rank(inc.severity) > _sev_rank(before)
    audit = (
        await db.execute(
            select(AuditLog).where(
                AuditLog.action == "incident_escalated_cloud"
            )
        )
    ).scalars().first()
    assert audit is not None


async def test_feedback_no_degrada(citizen, db):
    """Un incidente high nunca baja por ausencia de clases relevantes."""
    from app.domains.vigilancia.models import Event
    from app.worker import _feedback_incident

    ev_id, inc_id = await _mk_incident_low(db, citizen)
    inc = await db.get(Incident, inc_id)
    inc.severity = "high"
    await db.commit()
    ev = await db.get(Event, ev_id)
    escalated = await _feedback_incident(db, ev, {"person"})
    assert escalated is False
    await db.refresh(inc)
    assert inc.severity == "high"


async def test_feedback_person_sola_minimo_med(citizen, db):
    """person confirmada por cloud en incidente low de motion vacío
    eleva a med — la escena sí tenía a alguien."""
    from app.domains.vigilancia.models import Event
    from app.worker import _feedback_incident

    ev_id, inc_id = await _mk_incident_low(db, citizen)
    ev = await db.get(Event, ev_id)
    escalated = await _feedback_incident(db, ev, {"person"})
    assert escalated is True
    inc = await db.get(Incident, inc_id)
    assert inc.severity == "med"


async def test_feedback_critical_cambia_kind(citizen, db):
    from app.domains.vigilancia.models import Event
    from app.worker import _feedback_incident

    ev_id, inc_id = await _mk_incident_low(db, citizen)
    ev = await db.get(Event, ev_id)
    escalated = await _feedback_incident(db, ev, {"person", "knife"})
    assert escalated is True
    inc = await db.get(Incident, inc_id)
    assert inc.severity == "critical"
    assert inc.kind == "armed_intrusion"


# ---------- C0 espejo: allowlist ----------


def test_allowlist_excluye_ruido_coco():
    from app.worker import _DETECT_ALLOWLIST

    for noise in ("vase", "surfboard", "bottle", "toothbrush", "giraffe"):
        assert noise not in _DETECT_ALLOWLIST
    for signal in ("person", "car", "knife", "tv", "backpack"):
        assert signal in _DETECT_ALLOWLIST


def _sev_rank(sev: str) -> int:
    return {"low": 0, "med": 1, "medium": 1, "high": 2, "critical": 3}[sev]
