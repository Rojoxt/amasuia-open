from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.domains.vigilancia.models import AuditLog, UserProfile
from tests.test_citizen_intranet import _site_and_camera
from tests.test_evidence_requests import _as_user
from tests.test_scope_ledger import _clear_scope_overrides, _scope_override

REPORT_URL = "/vigilancia/incidents/report/"
STANDING_URL = "/vigilancia/me/report-standing/"


async def _create_report(citizen, description="Persona desconocida frente a casa"):
    response = await citizen.post(REPORT_URL, json={"description": description})
    assert response.status_code == 200
    return response.json()["incident_id"]


async def _review(citizen, incident_id, verdict, reason, previous_review_id=None):
    body = {"verdict": verdict, "reason": reason}
    if previous_review_id is not None:
        body["previous_review_id"] = previous_review_id
    response = await citizen.post(
        f"/vigilancia/staff/incidents/{incident_id}/report-review/", json=body
    )
    assert response.status_code == 200
    return response.json()


@pytest.mark.usefixtures("verified_report_phone")
async def test_report_suspension_cycle_reversal_and_natural_expiry(citizen, db):
    await _site_and_camera(db)
    first = await _create_report(citizen, "Primera versión del hecho")
    second = await _create_report(citizen, "Segunda versión del hecho")

    try:
        _scope_override(actor="platform-reviewer", districts=None)
        await _review(
            citizen, first, "confirmed_abuse", "Falsedad deliberada comprobada"
        )
        standing = (await citizen.get(STANDING_URL)).json()
        assert standing["points"] == 3
        assert standing["suspended"] is False
        assert standing["reports_suspended_until"] is None

        second_review = await _review(
            citizen, second, "confirmed_abuse", "Duplicación deliberada comprobada"
        )
        standing = (await citizen.get(STANDING_URL)).json()
        assert standing["points"] == 6
        assert standing["suspended"] is True
        assert standing["reports_suspended_until"] is not None
        first_until = standing["reports_suspended_until"]
        assert len(standing["counted_verdicts"]) == 2
        assert all("reason" not in row for row in standing["counted_verdicts"])

        blocked = await citizen.post(REPORT_URL, json={"description": "No debe entrar"})
        assert blocked.status_code == 403
        detail = blocked.json()["detail"]
        assert detail["error"] == "reports_suspended"
        assert detail["reports_suspended_until"] == standing["reports_suspended_until"]
        assert "abuso confirmado" in detail["reason"]

        history = await citizen.get("/vigilancia/incidents/my/")
        assert history.status_code == 200
        appeal = await citizen.post(
            "/vigilancia/support/",
            json={
                "category": "soporte",
                "subject": "Apelación de suspensión",
                "message": "Solicito revisión de la suspensión de reportes.",
                "nombre": "Ciudadano Prueba",
                "email": "citizen@example.com",
            },
        )
        assert appeal.status_code == 200

        correction = await _review(
            citizen,
            second,
            "pending",
            "La corrección exige una nueva revisión",
            second_review["review_id"],
        )
        standing = (await citizen.get(STANDING_URL)).json()
        assert standing["points"] == 3
        assert standing["suspended"] is False
        assert standing["reports_suspended_until"] is None

        await _review(
            citizen,
            second,
            "confirmed_abuse",
            "La nueva evidencia confirma el abuso",
            correction["review_id"],
        )
        repeated = (await citizen.get(STANDING_URL)).json()
        assert repeated["points"] == 6
        assert repeated["suspended"] is True
        assert repeated["reports_suspended_until"] is not None
        assert datetime.fromisoformat(repeated["reports_suspended_until"]) > (
            datetime.fromisoformat(first_until)
        )

        profile = await db.scalar(
            select(UserProfile).where(UserProfile.sub == "citizen-test-1")
        )
        profile.reports_suspended_until = datetime.now(UTC) - timedelta(minutes=1)
        await db.commit()
        assert (
            await citizen.post(REPORT_URL, json={"description": "Ya venció"})
        ).status_code == 200
    finally:
        _clear_scope_overrides()


@pytest.mark.usefixtures("verified_report_phone")
async def test_corroborated_and_pending_verdicts_do_not_score(citizen, db):
    await _site_and_camera(db)
    corroborated = await _create_report(citizen, "Reporte corroborado")
    pending = await _create_report(citizen, "Reporte pendiente")

    try:
        _scope_override(actor="platform-reviewer", districts=None)
        await _review(citizen, corroborated, "corroborated", "El hecho fue real")
        await _review(citizen, pending, "pending", "Aún falta revisar evidencia")
        standing = (await citizen.get(STANDING_URL)).json()
        assert standing["points"] == 0
        assert standing["counted_verdicts"] == []
        assert standing["suspended"] is False
    finally:
        _clear_scope_overrides()


@pytest.mark.usefixtures("verified_report_phone")
async def test_report_standing_dedupes_latest_review_and_uses_review_window(
    citizen, db
):
    await _site_and_camera(db)
    incident_id = await _create_report(citizen)

    try:
        _scope_override(actor="platform-reviewer", districts=None)
        first = await _review(
            citizen, incident_id, "confirmed_abuse", "Primera decisión de abuso"
        )
        await _review(
            citizen,
            incident_id,
            "confirmed_abuse",
            "Segunda decisión sobre el mismo reporte",
            first["review_id"],
        )
        standing = (await citizen.get(STANDING_URL)).json()
        assert standing["points"] == 3
        assert len(standing["counted_verdicts"]) == 1

        latest = await db.scalar(
            select(AuditLog)
            .where(
                AuditLog.action == "report_review",
                AuditLog.resource_id == str(incident_id),
            )
            .order_by(AuditLog.id.desc())
            .limit(1)
        )
        latest.ts = datetime.now(UTC) - timedelta(days=31)
        await db.commit()
        expired = (await citizen.get(STANDING_URL)).json()
        assert expired["points"] == 0
        assert expired["counted_verdicts"] == []
    finally:
        _clear_scope_overrides()


@pytest.mark.usefixtures("verified_report_phone")
async def test_staff_report_standing_detail_is_platform_only_and_scoped(citizen, db):
    await _site_and_camera(db)
    incident_id = await _create_report(citizen)

    try:
        _scope_override(actor="platform-reviewer", districts=None)
        await _review(
            citizen, incident_id, "confirmed_abuse", "Motivo interno de moderación"
        )
        staff_url = "/vigilancia/staff/users/citizen-test-1/report-standing/"
        detail = await citizen.get(staff_url)
        assert detail.status_code == 200
        payload = detail.json()
        assert payload["points"] == 3
        assert payload["incidents"][0]["incident_id"] == incident_id
        assert payload["incidents"][0]["reason"] == "Motivo interno de moderación"
        assert payload["incidents"][0]["verdict"] == "confirmed_abuse"

        citizen_standing = (await citizen.get(STANDING_URL)).json()
        assert citizen_standing["points"] == 3
        assert "reason" not in citizen_standing["counted_verdicts"][0]

        with _as_user("other-citizen"):
            other = await citizen.get(STANDING_URL)
        assert other.status_code == 200
        assert other.json()["points"] == 0
        assert other.json()["counted_verdicts"] == []

        _scope_override(actor="district-authority", districts=frozenset({"150106"}))
        assert (await citizen.get(staff_url)).status_code == 403
    finally:
        _clear_scope_overrides()
