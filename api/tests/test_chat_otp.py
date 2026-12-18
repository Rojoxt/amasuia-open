"""El OTP del chat acredita contacto de un único folio."""

from unittest.mock import AsyncMock

import pytest

from app.core.comms_client import CommsClient
from app.domains.vigilancia import chat_api

OWNER = {"X-Device-Id": "device-owner"}
OTHER = {"X-Device-Id": "device-other"}
NUMBER = "+51900000000"


async def setup_folio(client, monkeypatch):
    monkeypatch.setattr(chat_api, "_runtime_chat", AsyncMock(return_value=None))
    base = "/vigilancia/chat/sessions/"
    sid = (await client.post(base, json={}, headers=OWNER)).json()["id"]
    url = f"{base}{sid}/"
    r = await client.post(url + "turns/", json={"message": "Me robaron"}, headers=OWNER)
    folio = r.json()["user_message"]["meta"]["pre_report"]["folio"]
    return url, f"{url}reports/{folio}/phone/"


@pytest.mark.parametrize("channel", ["sms", "whatsapp"])
async def test_folio_contact(client, monkeypatch, channel):
    url, otp = await setup_folio(client, monkeypatch)
    sent = AsyncMock(
        return_value={
            "success": True,
            "session_id": "private-id",
            "channel": channel,
            "mode": "outbound",
            "sandbox": False,
        }
    )
    answer = {"verified": True, "phone_number": NUMBER, "channel": channel}
    check = AsyncMock(return_value=answer)
    monkeypatch.setattr(CommsClient, "generate_otp", sent)
    monkeypatch.setattr(CommsClient, "verify_otp", check)
    data = {"phone": "900000000", "channel": channel}
    for headers, status in (({}, 401), (OTHER, 404), (OWNER, 201), (OWNER, 429)):
        r = await client.post(otp + "request/", headers=headers, json=data)
        assert r.status_code == status
        assert "private-id" not in r.text
    sent.assert_awaited_once_with(NUMBER, channel, outbound=True)

    async def confirm(headers=OWNER):
        return await client.post(
            otp + "confirm/", headers=headers, json={"code": "314159"}
        )

    assert (await confirm(OTHER)).status_code == 404
    check.assert_not_awaited()
    for invalid in (
        {"verified": False, "success": True},
        {"phone_number": "+51911111111"},
        {"channel": "other"},
    ):
        check.return_value = {**answer, **invalid}
        assert (await confirm()).status_code == 400
    check.return_value = answer
    assert (await confirm()).json()["phone_verified_at"]
    assert (await confirm()).status_code == 409
    history = await client.get(url, headers=OWNER)
    assert history.json()["pre_report"]["phone_verified_at"]
    assert all(s not in history.text for s in (NUMBER, "314159", "private-id"))


async def test_no_sandbox_no_reverse(client, monkeypatch):
    _, otp = await setup_folio(client, monkeypatch)
    monkeypatch.setattr(
        CommsClient,
        "generate_otp",
        AsyncMock(
            return_value={
                "session_id": "test",
                "success": True,
                "sandbox": True,
                "mode": "reverse",
                "otp_code": "123456",
            }
        ),
    )
    r = await client.post(otp + "request/", headers=OWNER, json={"phone": NUMBER})
    assert r.status_code == 502
    assert "123456" not in r.text
    assert (
        await client.post(otp + "confirm/", headers=OWNER, json={"code": "123456"})
    ).status_code == 410


async def test_wrong_folio_and_attempt_limit(client, monkeypatch):
    _, otp = await setup_folio(client, monkeypatch)
    sent = AsyncMock(
        return_value={
            "success": True,
            "session_id": "test",
            "channel": "sms",
            "mode": "outbound",
            "sandbox": False,
        }
    )
    check = AsyncMock(return_value={"verified": False})
    monkeypatch.setattr(CommsClient, "generate_otp", sent)
    monkeypatch.setattr(CommsClient, "verify_otp", check)
    data = {"phone": NUMBER, "channel": "sms"}
    bad = otp.replace("WEB-", "OTHER-")
    assert (
        await client.post(bad + "request/", headers=OWNER, json=data)
    ).status_code == 404
    sent.assert_not_awaited()
    assert (
        await client.post(otp + "request/", headers=OWNER, json=data)
    ).status_code == 201
    for expected in [400] * 5 + [429]:
        r = await client.post(otp + "confirm/", headers=OWNER, json={"code": "123456"})
        assert r.status_code == expected
    assert check.await_count == 5
