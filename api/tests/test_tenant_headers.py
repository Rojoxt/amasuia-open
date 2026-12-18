"""Spec GEO-IA §D Fase A: builder canónico ADR-0004 y propagación de
X-User-ID en los clientes M2M — antes había 5 copias del bloque y
ninguna mandaba X-User-ID en llamadas con usuario conocido."""

import httpx
import pytest

from app.config import settings
from app.core.tenant_headers import tenant_headers


@pytest.fixture()
def capture(monkeypatch):
    """Intercepta httpx.AsyncClient inyectando un MockTransport que
    graba los requests — los clientes M2M construyen el client inline,
    así que la inyección va en el constructor de httpx."""
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json={"ok": True, "success": True, "text": "t",
            "nombres": "J", "apellidoPaterno": "P", "code": "ABC"})

    real = httpx.AsyncClient

    def factory(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return real(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", factory)
    return calls

def test_builder_emite_los_cuatro_canonicos(monkeypatch):
    monkeypatch.setattr(settings, "tectopia_org_id", "org-1")
    monkeypatch.setattr(settings, "tectopia_product_id", "prod-1")
    h = tenant_headers(api_key="k", user_id="user-9")
    assert h["X-Organization-ID"] == "org-1"
    assert h["X-Product-ID"] == "prod-1"
    assert h["X-User-ID"] == "user-9"
    assert h["X-Request-ID"]
    assert h["X-API-Key"] == "k"


def test_builder_request_id_unico_por_llamada():
    assert tenant_headers()["X-Request-ID"] != tenant_headers()["X-Request-ID"]


def test_builder_request_id_custom_se_respeta():
    assert tenant_headers(request_id="wa-sess-1")["X-Request-ID"] == "wa-sess-1"


def test_builder_sin_user_no_emite_cabecera():
    assert "X-User-ID" not in tenant_headers()


def test_builder_extra_merge():
    h = tenant_headers(extra={"X-App-Slug": "amasuia"})
    assert h["X-App-Slug"] == "amasuia"


async def test_comms_client_emite_headers_canonicos(capture, monkeypatch):
    monkeypatch.setattr(settings, "comms_gateway_url", "https://comms.test")
    monkeypatch.setattr(settings, "comms_gateway_api_key", "ck")
    monkeypatch.setattr(settings, "comms_profile_key", "pk")
    monkeypatch.setattr(settings, "tectopia_org_id", "org-1")
    monkeypatch.setattr(settings, "tectopia_product_id", "prod-1")
    from app.core.comms_client import CommsClient

    await CommsClient().send_sms("+51999", "hola")
    assert capture[0].url.host == "comms.test"
    h = capture[0].headers
    assert h["x-organization-id"] == "org-1"
    assert h["x-product-id"] == "prod-1"
    assert h["x-api-key"] == "ck"
    assert h["x-request-id"]


async def test_media_client_emite_headers_canonicos(capture, monkeypatch):
    monkeypatch.setattr(settings, "media_gateway_url", "https://media.test")
    monkeypatch.setattr(settings, "media_gateway_api_key", "mk")
    monkeypatch.setattr(settings, "tectopia_org_id", "org-1")
    monkeypatch.setattr(settings, "tectopia_product_id", "prod-1")
    from app.core.comms_client import MediaClient

    await MediaClient().analyze_image("b64", "prompt")
    h = capture[0].headers
    assert h["x-organization-id"] == "org-1"
    assert h["x-api-key"] == "mk"
    assert h["x-request-id"]


async def test_reniec_client_propaga_user_id(capture, monkeypatch):
    """X-User-ID: la consulta RENIEC se hace en nombre del ciudadano
    autenticado — el gateway puede auditar por usuario final."""
    monkeypatch.setattr(settings, "reniec_gateway_url", "https://reniec.test")
    monkeypatch.setattr(settings, "reniec_gateway_api_key", "rk")
    from app.core.reniec_client import ReniecClient

    await ReniecClient().lookup_dni("12345678", user_id="user-42")
    h = capture[0].headers
    assert h["x-user-id"] == "user-42"
    assert h["x-api-key"] == "rk"


async def test_reniec_client_sin_user_no_emite(capture, monkeypatch):
    monkeypatch.setattr(settings, "reniec_gateway_url", "https://reniec.test")
    monkeypatch.setattr(settings, "reniec_gateway_api_key", "rk")
    from app.core.reniec_client import ReniecClient

    await ReniecClient().lookup_dni("12345678")
    assert "x-user-id" not in capture[0].headers


async def test_referrals_client_headers_con_app_slug(capture, monkeypatch):
    monkeypatch.setattr(settings, "referrals_service_url", "https://ref.test")
    monkeypatch.setattr(settings, "referrals_api_key", "rfk")
    monkeypatch.setattr(settings, "tectopia_org_id", "org-1")
    from app.core.referrals_client import ReferralsClient

    client = ReferralsClient()
    await client._req("POST", "/v1/codes", {"type": "user"})
    h = capture[0].headers
    assert h["x-app-slug"] == "amasuia"
    assert h["x-organization-id"] == "org-1"
    assert h["x-request-id"]
    # dos requests → dos request-id distintos
    await client._req("POST", "/v1/codes", {"type": "user"})
    assert capture[0].headers["x-request-id"] != capture[1].headers["x-request-id"]
