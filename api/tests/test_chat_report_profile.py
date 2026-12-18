"""Folios preliminares del perfil, sin incidencias, cámaras ni mensajes."""

import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select

from app.core.comms_client import CommsClient
from app.domains.vigilancia import chat_api
from app.domains.vigilancia.models import UserProfile, UserVerification

DEV = {"X-Device-Id": "folio-private-device"}
BASE = "/vigilancia/chat/sessions/"
MINE = "/vigilancia/me/chat-reports/"
PHONE = "+51999880001"


async def _verify(client, monkeypatch, phone=PHONE):
    monkeypatch.setattr(chat_api, "_runtime_chat", AsyncMock(return_value=None))
    sid = (await client.post(BASE, json={}, headers=DEV)).json()["id"]
    resp = await client.post(
        f"{BASE}{sid}/turns/", json={"message": "Me robaron"}, headers=DEV
    )
    folio = resp.json()["user_message"]["meta"]["pre_report"]["folio"]
    endpoint = f"{BASE}{sid}/reports/{folio}/phone/"
    monkeypatch.setattr(
        CommsClient,
        "generate_otp",
        AsyncMock(
            return_value={
                "success": True,
                "mode": "outbound",
                "channel": "sms",
                "session_id": "gateway-id",
                "sandbox": False,
            }
        ),
    )
    monkeypatch.setattr(
        CommsClient,
        "verify_otp",
        AsyncMock(
            return_value={
                "verified": True,
                "phone_number": phone,
                "channel": "sms",
            }
        ),
    )
    sent = await client.post(
        endpoint + "request/", headers=DEV, json={"phone": phone, "channel": "sms"}
    )
    assert sent.status_code == 201
    checked = await client.post(
        endpoint + "confirm/", headers=DEV, json={"code": "987654"}
    )
    assert checked.status_code == 200
    history = await client.get(f"{BASE}{sid}/", headers=DEV)
    for private in ("verification_id", "citizen-test-1", phone, "gateway-id"):
        assert private not in history.text
    return folio


async def _claim(client, monkeypatch, sub="citizen-test-1", expected=1):
    monkeypatch.setattr(chat_api, "user_claims", lambda request: {"sub": sub})
    response = await client.post(
        BASE + "claim/", json={"device_id": DEV["X-Device-Id"]}
    )
    assert response.json()["claimed"] == expected


async def test_requires_login(client):
    assert (await client.get(MINE, headers=DEV)).status_code in (401, 403)


async def test_owned_folio_without_cameras(
    citizen, db, verified_report_phone, monkeypatch
):
    folio = await _verify(citizen, monkeypatch)
    assert (await citizen.get(MINE)).json()["items"] == []
    await _claim(citizen, monkeypatch)
    profile = await db.scalar(select(UserProfile))
    profile.reports_suspended_until = datetime.now(UTC) + timedelta(hours=1)
    await db.commit()
    resp = await citizen.get(MINE)
    result = resp.json()
    assert result["standing"]["suspended"] is True
    assert len(result["items"]) == 1
    assert result["items"][0]["folio"] == folio
    assert result["items"][0]["status"] == "preliminary"
    assert all(
        x not in resp.text for x in (PHONE, "Me robaron", "987654", "gateway-id")
    )
    profile.phone = "+51911110001"
    await db.commit()
    assert (await citizen.get(MINE)).json()["items"] == []


@pytest.mark.parametrize(
    "reason", ["other_owner", "same_suffix", "ambiguous", "revoked"]
)
async def test_never_link_on_partial_identity(
    citizen, db, verified_report_phone, monkeypatch, reason
):
    if reason == "ambiguous":
        now = datetime.now(UTC)
        db.add(UserProfile(sub="other", phone=PHONE[-9:], phone_verified_at=now))
        db.add(
            UserVerification(
                user_sub="other",
                kind="phone",
                status="approved",
                payload={"phone": PHONE[-9:]},
                reviewed_at=now,
            )
        )
        await db.commit()
    await _verify(
        citizen, monkeypatch, "+51911110001" if reason == "same_suffix" else PHONE
    )
    await _claim(
        citizen,
        monkeypatch,
        "other" if reason == "other_owner" else "citizen-test-1",
        expected=int(reason == "revoked"),
    )
    if reason == "revoked":
        proof = await db.scalar(select(UserVerification))
        proof.status = "rejected"
        await db.commit()
    assert (await citizen.get(MINE)).json()["items"] == []


async def test_signed_in_pagination(citizen, verified_report_phone, monkeypatch):
    monkeypatch.setattr(
        chat_api, "user_claims", lambda request: {"sub": "citizen-test-1"}
    )
    first = await _verify(citizen, monkeypatch)
    second = await _verify(citizen, monkeypatch)
    page = (await citizen.get(MINE, params={"limit": 1})).json()
    assert [item["folio"] for item in page["items"]] == [second]
    page = (
        await citizen.get(MINE, params={"limit": 1, "before": page["next_before"]})
    ).json()
    assert [item["folio"] for item in page["items"]] == [first]
    assert page["next_before"] is None


async def test_only_one_claim_wins(client, monkeypatch):
    await client.post(BASE, json={}, headers=DEV)
    monkeypatch.setattr(
        chat_api, "user_claims", lambda request: {"sub": request.headers["X-Test-Sub"]}
    )
    responses = await asyncio.gather(
        *(
            client.post(
                BASE + "claim/",
                headers={"X-Test-Sub": sub},
                json={"device_id": DEV["X-Device-Id"]},
            )
            for sub in ("alice", "bob")
        )
    )
    assert sorted(r.json()["claimed"] for r in responses) == [0, 1]


async def test_claim_verified_only(citizen, verified_report_phone, monkeypatch):
    folio = await _verify(citizen, monkeypatch)
    other = (await citizen.post(BASE, json={}, headers=DEV)).json()["id"]
    url = MINE + "claim/"
    wrong = {"X-Device-Id": "another-device"}
    assert (await citizen.post(url, headers=wrong)).json() == {"claimed": 0}
    assert (await citizen.post(url, headers=DEV)).json() == {"claimed": 1}
    assert (await citizen.post(url, headers=DEV)).json() == {"claimed": 0}
    assert (await citizen.get(MINE)).json()["items"][0]["folio"] == folio
    assert (await citizen.get(f"{BASE}{other}/", headers=DEV)).status_code == 200


@pytest.mark.parametrize("scenario", ["same", "same_suffix", "expired"])
async def test_profile_verified_after_chat_otp(citizen, db, monkeypatch, scenario):
    from app.core.cache import get_redis
    from app.domains.vigilancia.chat_report_profile import pending_key
    from app.domains.vigilancia.models import ChatMessage

    folio = await _verify(citizen, monkeypatch)
    message = await db.scalar(select(ChatMessage).where(ChatMessage.role == "user"))
    assert message.report_verification_id is None
    phone = "+51911110001" if scenario == "same_suffix" else PHONE
    if scenario == "expired":
        key = pending_key(message.session_id, message.meta["pre_report"], PHONE)
        await get_redis().delete(key)
    now = datetime.now(UTC)
    sub = "citizen-test-1"
    db.add(UserProfile(sub=sub, phone=phone, phone_verified_at=now))
    db.add(
        UserVerification(
            user_sub=sub,
            kind="phone",
            status="approved",
            payload={"phone": phone},
            reviewed_at=now,
        )
    )
    await db.commit()
    await _claim(citizen, monkeypatch, expected=0)
    assert (await citizen.get(MINE)).json()["items"] == []
    url = MINE + "claim/"
    count = int(scenario == "same")
    assert (await citizen.post(url, headers=DEV)).json() == {"claimed": count}
    assert (await citizen.post(url, headers=DEV)).json() == {"claimed": 0}
    items = (await citizen.get(MINE)).json()["items"]
    assert [item["folio"] for item in items] == ([folio] if count else [])
