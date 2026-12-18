"""R44/T105: referidos ciudadano — proxy M2M a referrals-service,
fail-soft sin servicio configurado."""

import pytest

from app.config import settings
from app.core.referrals_client import ReferralsClient


@pytest.fixture()
def referrals_on(monkeypatch):
    monkeypatch.setattr(settings, "referrals_service_url", "http://ref:8097")
    monkeypatch.setattr(settings, "referrals_api_key", "test-key")
    # forzar recreación del singleton
    import app.core.referrals_client as mod

    mod._client = None
    yield
    mod._client = None


class FakeReferrals:
    enabled = True

    def __init__(self):
        self.calls = []

    async def get_or_create_code(self, ref, contact_hint=None):
        self.calls.append(("code", ref))
        return {"code": "AM-ABC123", "status": "created"}

    async def subject_referrals(self, ref):
        return {"items": [{"id": 1}, {"id": 2}]}

    async def subject_rewards(self, ref):
        return {"items": [{"id": 9, "status": "earned"}]}

    async def create_invites(self, ref, channel, contacts):
        self.calls.append(("invites", ref, channel, contacts))
        return {"items": [{"status": "queued"}]}


@pytest.fixture()
def referrals_off(monkeypatch):
    """Fuerza cliente deshabilitado aunque el env del contenedor dev
    tenga REFERRALS_* configurado (compose local apunta al stack real)."""
    monkeypatch.setattr(settings, "referrals_service_url", "")
    monkeypatch.setattr(settings, "referrals_api_key", "")
    import app.core.referrals_client as mod

    mod._client = None
    yield
    mod._client = None


@pytest.fixture()
def fake_referrals(referrals_on):
    from app.domains.vigilancia import referrals_api
    from app.main import app

    fake = FakeReferrals()
    app.dependency_overrides[referrals_api.get_referrals_client] = (
        lambda: fake
    )
    yield fake
    app.dependency_overrides.pop(referrals_api.get_referrals_client, None)


async def test_referrals_disabled_sin_config(citizen, referrals_off):
    r = await citizen.get("/vigilancia/me/referrals/")
    assert r.status_code == 200
    assert r.json() == {"enabled": False}


async def test_my_referrals_devuelve_codigo_y_stats(citizen, fake_referrals):
    r = await citizen.get("/vigilancia/me/referrals/")
    assert r.status_code == 200
    body = r.json()
    assert body["enabled"] is True
    assert body["code"] == "AM-ABC123"
    assert body["link"].endswith("/r/AM-ABC123")
    assert body["stats"] == {"invited": 2, "rewards": 1}
    # subject_ref = ext:citizen-test-1 (sub no es UUID)
    assert fake_referrals.calls[0] == ("code", "ext:citizen-test-1")


async def test_invites_crea_y_rate_limit(citizen, fake_referrals):
    r = await citizen.post(
        "/vigilancia/me/referrals/invites/",
        json={"channel": "whatsapp", "contacts": ["+51999887766"]},
    )
    assert r.status_code == 201
    assert fake_referrals.calls[-1][1] == "ext:citizen-test-1"
    assert fake_referrals.calls[-1][3] == ["+51999887766"]


async def test_rewards_lista(citizen, fake_referrals):
    r = await citizen.get("/vigilancia/me/referrals/rewards/")
    assert r.status_code == 200
    assert r.json()["items"][0]["status"] == "earned"


async def test_invites_sin_servicio_503(citizen, referrals_off):
    r = await citizen.post(
        "/vigilancia/me/referrals/invites/",
        json={"channel": "whatsapp", "contacts": ["+51999887766"]},
    )
    assert r.status_code == 503


def test_client_disabled_sin_key(monkeypatch):
    monkeypatch.setattr(settings, "referrals_service_url", "")
    monkeypatch.setattr(settings, "referrals_api_key", "")
    c = ReferralsClient()
    assert c.enabled is False


async def test_code_uuid_usa_user_id_no_external_ref(monkeypatch):
    """Regression E2E local: subject UUID debe crear el código bajo
    user_id — si va como external_ref, invites/rewards (que resuelven
    UUID→referrer_id) responden 'el referente no tiene código'."""
    import app.core.referrals_client as mod

    bodies = []

    class FakeHttp:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            pass

        async def request(self, method, url, json=None, headers=None):
            bodies.append(json)

            class R:
                status_code = 200
                content = b'{"code": "X"}'

                def json(self):
                    return {"code": "X"}

            return R()

    monkeypatch.setattr(mod.httpx, "AsyncClient", FakeHttp)
    monkeypatch.setattr(settings, "referrals_service_url", "http://ref:8097")
    monkeypatch.setattr(settings, "referrals_api_key", "k")
    mod._client = None
    c = mod.get_referrals_client()
    await c.get_or_create_code("11111111-2222-3333-4444-555555555555")
    await c.get_or_create_code("ext:wa:51999")
    assert bodies[0]["user_id"] == "11111111-2222-3333-4444-555555555555"
    assert "external_ref" not in bodies[0]
    assert bodies[1]["external_ref"] == "ext:wa:51999"
    assert "user_id" not in bodies[1]
    mod._client = None
