from sqlalchemy import select

from app.domains.vigilancia.models import AuditLog, Incident
from tests.test_scope_ledger import _clear_scope_overrides, _rig, _scope_override


async def test_report_review_is_auditable_and_reversible(citizen, db):
    site_id, _, _ = await _rig(citizen)
    report = Incident(site_id=site_id, kind="citizen_report")
    automatic = Incident(site_id=site_id, kind="motion")
    db.add_all([report, automatic])
    await db.commit()
    url = f"/vigilancia/staff/incidents/{report.id}/report-review/"
    body = {"verdict": "confirmed_abuse", "reason": "Duplicación deliberada comprobada"}

    try:
        _scope_override()
        assert (await citizen.post(url, json=body)).status_code == 403
        _scope_override(actor="platform-reviewer", districts=None)
        other = f"/vigilancia/staff/incidents/{automatic.id}/report-review/"
        assert (await citizen.post(other, json=body)).status_code == 404
        initial = await citizen.get(url)
        assert initial.json() == {"verdict": "pending", "review_id": None}

        response = await citizen.post(url, json=body)
        assert response.status_code == 200
        saved = response.json()
        repeated = await citizen.post(url, json=body)
        assert repeated.json() == saved

        correction = {
            "verdict": "pending",
            "reason": "Nueva evidencia requiere revisar el caso",
            "previous_review_id": saved["review_id"],
        }
        restored = await citizen.post(url, json=correction)
        assert restored.status_code == 200
        assert restored.json()["verdict"] == "pending"
        assert (await citizen.post(url, json=body)).status_code == 409
    finally:
        _clear_scope_overrides()

    records = (
        await db.scalars(
            select(AuditLog)
            .where(AuditLog.action == "report_review")
            .order_by(AuditLog.id)
        )
    ).all()
    assert [row.detail["verdict"] for row in records] == ["confirmed_abuse", "pending"]
    assert records[1].detail["previous_review_id"] == records[0].id
    assert all(row.actor_user_id == "platform-reviewer" for row in records)
