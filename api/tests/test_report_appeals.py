from datetime import UTC, datetime, timedelta

import pytest

from app.domains.vigilancia.models import AuditLog
from tests.test_citizen_intranet import _site_and_camera
from tests.test_evidence_requests import _as_user
from tests.test_report_standing import STANDING_URL, _create_report, _review
from tests.test_scope_ledger import _clear_scope_overrides, _scope_override

QUEUE_URL = "/vigilancia/staff/report-appeals/"


@pytest.mark.usefixtures("verified_report_phone")
async def test_appeal_correction_is_audited_and_lifts_suspension(citizen, db):
    await _site_and_camera(db)
    first = await _create_report(citizen)
    second = await _create_report(citizen)
    url = f"/vigilancia/me/reports/{second}/appeals/"
    staff_url = f"/vigilancia/staff/incidents/{second}/report-appeals/"
    try:
        _scope_override(actor="platform-reviewer", districts=None)
        await _review(citizen, first, "confirmed_abuse", "Primer abuso comprobado")
        review = await _review(citizen, second, "confirmed_abuse", "Segundo abuso")
        assert (await citizen.get(STANDING_URL)).json()["suspended"]

        body = {"review_id": review["review_id"], "reason": "Hay un error de fecha"}
        first_send = await citizen.post(url, json=body)
        assert first_send.status_code == 200
        appeal = first_send.json()
        assert appeal["status"] == "pending"
        assert (await citizen.post(url, json=body)).json() == appeal
        assert (await citizen.get(staff_url)).json() == [appeal]
        assert (await citizen.get(QUEUE_URL)).json() == [
            {**appeal, "incident_id": second}
        ]
        assert (
            await citizen.get(QUEUE_URL, params={"after_id": appeal["id"]})
        ).json() == []

        review_url = f"/vigilancia/staff/incidents/{second}/report-review/"
        correction = {
            "verdict": "pending",
            "reason": "Fecha corregida tras revisar la apelación",
            "previous_review_id": review["review_id"],
            "appeal_id": appeal["id"],
        }
        invalid = {**correction, "appeal_id": appeal["id"] + 999}
        assert (await citizen.post(review_url, json=invalid)).status_code == 409
        resolved = await citizen.post(review_url, json=correction)
        assert resolved.status_code == 200
        assert (
            await citizen.post(review_url, json=correction)
        ).json() == resolved.json()
        history = (await citizen.get(url)).json()
        assert history == [{**appeal, "status": "corrected"}]
        assert (await citizen.get(QUEUE_URL)).json() == []
        assert not (await citizen.get(STANDING_URL)).json()["suspended"]
        assert (await citizen.post(url, json=body)).status_code == 409
    finally:
        _clear_scope_overrides()


@pytest.mark.usefixtures("verified_report_phone")
async def test_appeal_upheld_and_superseded(citizen, db):
    await _site_and_camera(db)
    first = await _create_report(citizen)
    second = await _create_report(citizen)
    try:
        _scope_override(actor="platform-reviewer", districts=None)
        for incident, status in ((first, "upheld"), (second, "superseded")):
            review = await _review(
                citizen, incident, "confirmed_abuse", "Abuso comprobado"
            )
            url = f"/vigilancia/me/reports/{incident}/appeals/"
            reply = await citizen.post(
                url,
                json={"review_id": review["review_id"], "reason": "Solicito revisión"},
            )
            assert reply.status_code == 200
            decision = {
                "verdict": "confirmed_abuse",
                "reason": "Veredicto revisado",
                "previous_review_id": review["review_id"],
            }
            if status == "upheld":
                decision["appeal_id"] = reply.json()["id"]
            response = await citizen.post(
                f"/vigilancia/staff/incidents/{incident}/report-review/", json=decision
            )
            assert response.status_code == 200
            assert (await citizen.get(url)).json()[0]["status"] == status
            if status == "upheld":
                repeat = await citizen.post(
                    url,
                    json={
                        "review_id": response.json()["review_id"],
                        "reason": "Solicito revisión nuevamente",
                    },
                )
                assert repeat.status_code == 409
        assert (await citizen.get(QUEUE_URL)).json() == []
        assert (await citizen.get(STANDING_URL)).json()["suspended"]
    finally:
        _clear_scope_overrides()


@pytest.mark.usefixtures("verified_report_phone")
async def test_appeal_requires_ownership_and_platform_review(citizen, db):
    await _site_and_camera(db)
    incident = await _create_report(citizen)
    url = f"/vigilancia/me/reports/{incident}/appeals/"
    staff_url = f"/vigilancia/staff/incidents/{incident}/report-appeals/"
    try:
        _scope_override(actor="platform-reviewer", districts=None)
        review = await _review(citizen, incident, "confirmed_abuse", "Abuso comprobado")
        body = {"review_id": review["review_id"], "reason": "Solicito revisión"}
        with _as_user("unrelated-citizen"):
            assert (await citizen.get(url)).status_code == 404
            assert (await citizen.post(url, json=body)).status_code == 404
        _scope_override(actor="district-reviewer", districts=["150133"])
        assert (await citizen.get(staff_url)).status_code == 403
        assert (await citizen.get(QUEUE_URL)).status_code == 403
    finally:
        _clear_scope_overrides()


@pytest.mark.usefixtures("verified_report_phone")
async def test_upholding_an_appeal_does_not_restart_the_scoring_window(citizen, db):
    await _site_and_camera(db)
    incident = await _create_report(citizen)
    try:
        _scope_override(actor="platform-reviewer", districts=None)
        review = await _review(citizen, incident, "confirmed_abuse", "Abuso comprobado")
        appeal = await citizen.post(
            f"/vigilancia/me/reports/{incident}/appeals/",
            json={"review_id": review["review_id"], "reason": "Solicito revisión"},
        )
        assert appeal.status_code == 200
        entry = await db.get(AuditLog, review["review_id"])
        entry.ts = datetime.now(UTC) - timedelta(days=31)
        await db.commit()
        assert (await citizen.get(STANDING_URL)).json()["points"] == 0
        eligibility_url = f"/vigilancia/me/reports/{incident}/appeal-eligibility/"
        assert (await citizen.get(eligibility_url)).json() == {
            "review_id": None,
        }
        response = await citizen.post(
            f"/vigilancia/staff/incidents/{incident}/report-review/",
            json={
                "verdict": "confirmed_abuse",
                "reason": "Se mantiene el veredicto",
                "previous_review_id": review["review_id"],
                "appeal_id": appeal.json()["id"],
            },
        )
        assert response.status_code == 200
        assert (await citizen.get(STANDING_URL)).json()["points"] == 0
        assert (await citizen.get(eligibility_url)).json() == {"review_id": None}
    finally:
        _clear_scope_overrides()


@pytest.mark.usefixtures("verified_report_phone")
async def test_appeal_eligibility_uses_current_verdict_and_author(citizen, db):
    await _site_and_camera(db)
    incident = await _create_report(citizen)
    url = f"/vigilancia/me/reports/{incident}/appeal-eligibility/"
    try:
        _scope_override(actor="platform-reviewer", districts=None)
        assert (await citizen.get(url)).json() == {"review_id": None}
        review = await _review(citizen, incident, "confirmed_abuse", "Abuso comprobado")
        entry = await db.get(AuditLog, review["review_id"])
        entry.ts = datetime.now(UTC) - timedelta(days=31)
        await db.commit()
        assert (await citizen.get(STANDING_URL)).json()["points"] == 0
        assert (await citizen.get(url)).json() == {"review_id": review["review_id"]}
        with _as_user("unrelated-citizen"):
            assert (await citizen.get(url)).status_code == 404
    finally:
        _clear_scope_overrides()
