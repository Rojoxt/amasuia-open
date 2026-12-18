from datetime import UTC, datetime

from app.domains.vigilancia.models import Event, Incident, IncidentEvent
from tests.test_chat_folio_evidence import _ready
from tests.test_evidence_requests import _as_user, _camera, _site_with_agent


async def test_receipts_require_auth(client):
    for path in ("/me/chat-reports/WEB-0123456789ABCDEF", "/incidents/my/1"):
        assert (await client.get(f"/vigilancia{path}/pdf/")).status_code in (401, 403)


async def test_web_followup_without_runtime(client, monkeypatch):
    from unittest.mock import AsyncMock

    from app.domains.vigilancia import chat_api
    from tests.test_chat_report_profile import BASE, DEV

    runtime = AsyncMock(return_value=None)
    monkeypatch.setattr(chat_api, "_runtime_chat", runtime)
    sid = (await client.post(BASE, json={}, headers=DEV)).json()["id"]
    url = f"{BASE}{sid}/turns/"
    first = await client.post(
        url, headers=DEV, json={"message": "Me quitaron el celular"}
    )
    folio = first.json()["user_message"]["meta"]["pre_report"]["folio"]
    runtime.reset_mock()
    for text in ("Mándame el reporte en PDF", "El que acabaste de crear"):
        answer = await client.post(url, headers=DEV, json={"message": text})
        content = answer.json()["assistant_message"]["content"]
        assert folio in content and "Mis incidencias" in content
    runtime.assert_not_awaited()


async def test_private_receipt(citizen, db, verified_report_phone, monkeypatch):
    search, body = await _ready(citizen, db, monkeypatch)
    path = search.replace("/evidence/", "/pdf/")
    before = await citizen.get(path)
    assert before.status_code == 200
    assert before.headers["cache-control"] == "private, no-store"
    assert before.headers["content-type"] == "application/pdf"
    assert 'attachment; filename="amasuia-WEB-' in before.headers["content-disposition"]
    with _as_user("other"):
        assert (await citizen.get(path)).status_code == 404
    response = await citizen.post(search, json=body)
    assert response.status_code in (200, 201)
    after = await citizen.get(path)
    assert after.status_code == 200 and after.content.startswith(b"%PDF-")


async def test_site_receipt_and_auxiliary_camera(citizen, db):
    site_id, _ = await _site_with_agent(citizen)
    camera_id = await _camera(citizen, site_id, "CAM-PRIVATE")
    ev = Event(
        camera_id=camera_id,
        site_id=site_id,
        source="citizen_whatsapp",
        ts=datetime.now(UTC),
        objects=[{"class": "whatsapp", "note": "PRIVATE-NOTE"}],
        severity_tentative="low",
    )
    db.add(ev)
    await db.flush()
    case = Incident(
        site_id=site_id,
        first_event_id=ev.id,
        kind="citizen_report",
        district_code="150101",
        status="expired",
        resolved_at=datetime.now(UTC),
    )
    db.add(case)
    await db.flush()
    db.add(IncidentEvent(event_id=ev.id, incident_id=case.id))
    await db.commit()
    base = "/vigilancia/incidents/my/"
    detail = f"{base}{case.id}/"
    for path in (base, detail):
        response = await citizen.get(path)
        assert response.status_code == 200
        assert (
            "CAM-PRIVATE" not in response.text and "PRIVATE-NOTE" not in response.text
        )
        assert "Reporte por WhatsApp" in response.text
        assert "150101" not in response.text
    receipt = await citizen.get(detail + "pdf/")
    assert receipt.status_code == 200 and receipt.content.startswith(b"%PDF-")
    with _as_user("other"):
        assert (await citizen.get(detail + "pdf/")).status_code == 404
    case.kind = "intrusion"
    await db.commit()
    assert (await citizen.get(detail + "pdf/")).status_code == 404
