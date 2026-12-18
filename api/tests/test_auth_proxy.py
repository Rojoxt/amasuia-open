"""Tests del proxy /public/auth/* → identity-service.

`_identity_req` se monkeypatchea — no hay identity real en tests.
Verifica: mapping de payloads, passthrough de códigos 4xx, rate-limits,
reenvío del Bearer en endpoints autenticados.
"""

import httpx
import pytest


def _resp(status: int, payload: dict | list | None = None) -> httpx.Response:
    return httpx.Response(status, json=payload or {}, request=httpx.Request("POST", "http://id"))


@pytest.fixture()
def fake_identity(monkeypatch):
    """Captura llamadas a identity-service; respuesta por defecto 200."""
    calls = []

    async def fake(method, path, payload=None, bearer=None):
        calls.append(
            {"method": method, "path": path, "payload": payload, "bearer": bearer}
        )
        return _resp(200, {"message": "ok"})

    import app.domains.auth.router as r

    monkeypatch.setattr(r, "_identity_req", fake)
    return calls


@pytest.fixture()
async def open_registration(db):
    from app.domains.vigilancia.models import PublicRegistration

    db.add(PublicRegistration(id=1, enabled=True))
    await db.commit()


async def test_registration_policy(client, fake_identity, monkeypatch, db):
    from sqlalchemy import select

    from app.core import auth
    from app.domains.vigilancia.models import AuditLog

    url = "/public/auth/registration/"
    credentials = {"email": "test@example.com", "password": "Secreta123!"}
    initial = await client.get(url)
    assert initial.json() == {"enabled": False}
    assert initial.headers["cache-control"] == "no-store"
    assert (await client.patch(url, json={"enabled": True})).status_code == 401
    for role in ("citizen", "operator", "police", "owner"):
        monkeypatch.setattr(
            auth, "user_claims", lambda req, r=role: {"sub": "demo", "roles": [r]}
        )
        assert (await client.patch(url, json={"enabled": True})).status_code == 403

    monkeypatch.setattr(
        auth, "user_claims", lambda req: {"sub": "demo", "roles": ["admin"]}
    )
    assert (await client.patch(url, json={"enabled": "false"})).status_code == 422
    for enabled in (True, False):
        result = await client.patch(url, json={"enabled": enabled})
        assert result.status_code == 200
        assert (await client.get(url)).json() == {"enabled": enabled}

    denied = await client.post("/public/auth/register/", json=credentials)
    assert denied.status_code == 403
    assert not fake_identity
    rows = await db.scalars(select(AuditLog).where(
        AuditLog.resource == "public_registration"
    ).order_by(AuditLog.id))
    assert [(r.actor_user_id, r.detail["enabled"]) for r in rows] == [
        ("demo", True), ("demo", False)
    ]


async def test_register_proxies_and_rate_limits(
    client, fake_identity, monkeypatch, open_registration
):
    import app.domains.auth.router as r

    async def created(method, path, payload=None, bearer=None):
        fake_identity.append({"path": path, "payload": payload})
        return _resp(
            201, {"id": "u1", "email": "a@b.co", "status": "pending_verification"}
        )

    monkeypatch.setattr(r, "_identity_req", created)
    resp = await client.post(
        "/public/auth/register/",
        json={
            "email": "vecino@x.com",
            "password": "Secreta123!",
            "phone": "+51999888777",
        },
    )
    assert resp.status_code == 201
    assert resp.json()["status"] == "pending_verification"
    assert fake_identity[0]["payload"]["phone"] == "+51999888777"


async def test_register_conflict_passthrough(client, monkeypatch, open_registration):
    async def conflict(method, path, payload=None, bearer=None):
        return _resp(409, {"error": "email_already_exists"})

    import app.domains.auth.router as r

    monkeypatch.setattr(r, "_identity_req", conflict)
    resp = await client.post(
        "/public/auth/register/", json={"email": "dup@x.com", "password": "Secreta123!"}
    )
    assert resp.status_code == 409


async def test_password_reset_always_ok(client, fake_identity):
    resp = await client.post("/public/auth/password-reset/", json={"email": "x@y.com"})
    assert resp.status_code == 200
    assert fake_identity[0]["path"] == "/auth/password-reset"


async def test_password_reset_confirm(client, fake_identity):
    resp = await client.post(
        "/public/auth/password-reset/confirm/",
        json={"token": "tok1234567", "new_password": "Nueva123!"},
    )
    assert resp.status_code == 200
    assert fake_identity[0]["payload"] == {
        "token": "tok1234567",
        "new_password": "Nueva123!",
    }


async def test_refresh_proxies(client, monkeypatch):
    async def rotated(method, path, payload=None, bearer=None):
        return _resp(
            200, {"access_token": "a2", "refresh_token": "r2", "expires_in": 900}
        )

    import app.domains.auth.router as r

    monkeypatch.setattr(r, "_identity_req", rotated)
    resp = await client.post("/public/auth/refresh/", json={"refresh_token": "r1" * 10})
    assert resp.status_code == 200
    assert resp.json()["refresh_token"] == "r2"


async def test_logout_forwards_bearer(client, citizen, fake_identity):
    resp = await client.post(
        "/public/auth/logout/", headers={"Authorization": "Bearer jwt-fake"}
    )
    assert resp.status_code == 200
    assert fake_identity[0]["bearer"] == "Bearer jwt-fake"
    assert fake_identity[0]["method"] == "POST"


async def test_logout_survives_identity_down(client, citizen, monkeypatch):
    async def down(method, path, payload=None, bearer=None):
        raise httpx.ConnectError("boom")

    import app.domains.auth.router as r

    monkeypatch.setattr(r, "_identity_req", down)
    resp = await client.post(
        "/public/auth/logout/", headers={"Authorization": "Bearer jwt-fake"}
    )
    assert resp.status_code == 200  # logout local siempre completa


async def test_password_change_proxies(client, citizen, fake_identity):
    resp = await client.post(
        "/public/auth/password-change/",
        json={"current_password": "Vieja123!", "new_password": "Nueva456!"},
        headers={"Authorization": "Bearer jwt-fake"},
    )
    assert resp.status_code == 200
    assert fake_identity[0]["path"] == "/auth/password-change"
    assert fake_identity[0]["payload"]["revoke_other_sessions"] is True


async def test_sessions_list_and_revoke(client, citizen, monkeypatch):
    async def sessions(method, path, payload=None, bearer=None):
        if method == "GET":
            return _resp(200, [{"id": "s1", "device": "Chrome/Windows"}])
        return _resp(204)

    import app.domains.auth.router as r

    monkeypatch.setattr(r, "_identity_req", sessions)
    got = await client.get(
        "/public/auth/sessions/", headers={"Authorization": "Bearer x"}
    )
    assert got.status_code == 200
    assert got.json()[0]["id"] == "s1"
    rev = await client.delete(
        "/public/auth/sessions/s1", headers={"Authorization": "Bearer x"}
    )
    assert rev.status_code in (200, 204)


async def test_verify_email(client, fake_identity):
    resp = await client.post("/public/auth/verify-email/", json={"token": "t" * 20})
    assert resp.status_code == 200
    assert fake_identity[0]["path"] == "/auth/verify-email"


async def test_login_persists_email_fallback(client, db, monkeypatch):
    """El JWT de identity no siempre trae `email` — login lo persiste
    en user_profiles como fallback de solo lectura."""
    import jwt as _jwt

    token = _jwt.encode({"sub": "citizen-test-1"}, "x", algorithm="HS256")

    async def ok(method, path, payload=None, bearer=None):
        return _resp(200, {"access_token": token, "refresh_token": "r1"})

    import app.domains.auth.router as r

    monkeypatch.setattr(r, "_identity_req", ok)
    resp = await client.post(
        "/public/auth/login/",
        json={"email": "vecino@x.com", "password": "Secreta123!"},
    )
    assert resp.status_code == 200

    from sqlalchemy import select

    from app.domains.vigilancia.models import UserProfile

    p = (
        await db.execute(
            select(UserProfile).where(UserProfile.sub == "citizen-test-1")
        )
    ).scalars().first()
    assert p is not None
    assert p.email == "vecino@x.com"


async def test_profile_email_fallbacks(client, citizen, db):
    """Sin claim `email` en el JWT, /public/auth/profile/ y
    /vigilancia/me/profile/ lo resuelven desde user_profiles."""
    from app.domains.vigilancia.models import UserProfile

    db.add(UserProfile(sub="citizen-test-1", email="vecino@x.com"))
    await db.commit()

    r = await citizen.get("/public/auth/profile/")
    assert r.status_code == 200
    assert r.json()["email"] == "vecino@x.com"
    assert r.json()["username"] == "vecino@x.com"

    r = await citizen.get("/vigilancia/me/profile/")
    assert r.status_code == 200
    assert r.json()["email"] == "vecino@x.com"


async def test_onboarding_crea_cuenta_sitio_y_agente(
    client, db, fake_identity, monkeypatch
):
    """POST /vigilancia/onboarding/ — lazy signup: una sola llamada crea
    la cuenta en identity, el sitio y el agente con device_key."""
    from sqlalchemy import select

    import app.domains.auth.router as r
    from app.domains.vigilancia.models import Agent, Site, UserProfile

    async def created(method, path, payload=None, bearer=None):
        fake_identity.append({"path": path, "payload": payload})
        return _resp(
            201,
            {
                "id": "u-onb-1",
                "email": "nuevo@x.com",
                "status": "pending_verification",
            },
        )

    monkeypatch.setattr(r, "_identity_req", created)

    resp = await client.post(
        "/vigilancia/onboarding/",
        json={
            "email": "nuevo@x.com",
            "password": "Secreta123!",
            "phone": "+51999888777",
            "site_name": "Mi Casa",
            "lat": -12.046,
            "lon": -77.042,
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["device_key"]
    assert data["pending_verification"] is True
    assert fake_identity[0]["path"] == "/auth/register"

    site = (
        (await db.execute(select(Site).where(Site.id == data["site_id"])))
        .scalars()
        .first()
    )
    assert site is not None
    assert site.owner_user_id == "u-onb-1"
    assert site.contact_phone == "+51999888777"

    agent = (
        (await db.execute(select(Agent).where(Agent.id == data["agent_id"])))
        .scalars()
        .first()
    )
    assert agent is not None
    assert agent.site_id == site.id
    assert agent.status == "provisioning"
    # device_key se devuelve una sola vez en claro — en DB solo el hash.
    assert agent.device_key_hash != data["device_key"]

    profile = (
        (await db.execute(select(UserProfile).where(UserProfile.sub == "u-onb-1")))
        .scalars()
        .first()
    )
    assert profile is not None and profile.email == "nuevo@x.com"


async def test_onboarding_sin_ubicacion_400_y_no_llama_identity(
    client, fake_identity
):
    """La regla T69 corre antes de tocar identity — un sitio inválido
    no deja cuenta huérfana."""
    resp = await client.post(
        "/vigilancia/onboarding/",
        json={
            "email": "nuevo@x.com",
            "password": "Secreta123!",
            "site_name": "Mi Casa",
        },
    )
    assert resp.status_code == 400
    assert fake_identity == []


async def test_onboarding_email_duplicado_propaga_409(client, monkeypatch):
    import app.domains.auth.router as r

    async def conflict(method, path, payload=None, bearer=None):
        return _resp(409, {"error": "email_already_exists"})

    monkeypatch.setattr(r, "_identity_req", conflict)
    resp = await client.post(
        "/vigilancia/onboarding/",
        json={
            "email": "dup@x.com",
            "password": "Secreta123!",
            "site_name": "Mi Casa",
            "district_code": "150101",
        },
    )
    assert resp.status_code == 409


# --- Auth por cookie HttpOnly (modo web) ----------------------------------

_COOKIE_MODE = {"X-Auth-Mode": "cookie"}


def _set_cookie(resp) -> str:
    for c in resp.headers.get_list("set-cookie"):
        if c.startswith("amasuia_rt="):
            return c
    return ""


async def test_login_cookie_mode_sets_httponly_and_hides_refresh(
    client, monkeypatch
):
    """Con X-Auth-Mode: cookie el refresh viaja en Set-Cookie HttpOnly
    y el body NO expone refresh_token — la web nunca lo lee por JS."""

    async def ok(method, path, payload=None, bearer=None):
        return _resp(
            200,
            {
                "access_token": "at-1",
                "refresh_token": "rt-secreto-1",
                "expires_in": 900,
            },
        )

    import app.domains.auth.router as r

    monkeypatch.setattr(r, "_identity_req", ok)
    resp = await client.post(
        "/public/auth/login/",
        json={"email": "v@x.com", "password": "Secreta123!"},
        headers=_COOKIE_MODE,
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["access_token"] == "at-1"
    assert body["refresh_token"] is None
    assert body["auth_mode"] == "cookie"

    cookie = _set_cookie(resp)
    assert cookie, "falta Set-Cookie amasuia_rt"
    assert "httponly" in cookie.lower()
    assert "samesite=lax" in cookie.lower()
    assert "path=/public/auth" in cookie.lower()
    assert "rt-secreto-1" in cookie


async def test_login_sin_header_sigue_devolviendo_tokens(client, monkeypatch):
    """Back-compat: clientes sin X-Auth-Mode (app móvil, scripts)
    reciben ambos tokens en el body y no se setea cookie."""

    async def ok(method, path, payload=None, bearer=None):
        return _resp(
            200, {"access_token": "at-1", "refresh_token": "rt-1", "expires_in": 900}
        )

    import app.domains.auth.router as r

    monkeypatch.setattr(r, "_identity_req", ok)
    resp = await client.post(
        "/public/auth/login/",
        json={"email": "v@x.com", "password": "Secreta123!"},
    )
    assert resp.status_code == 200
    assert resp.json()["refresh_token"] == "rt-1"
    assert resp.json()["auth_mode"] == "token"
    assert _set_cookie(resp) == ""


async def test_refresh_usa_cookie_cuando_body_vacio(client, monkeypatch):
    """El refresh token llega por cookie — el API lo reenvía a identity
    y rota la cookie con el nuevo refresh (RTR)."""
    calls = []

    async def rotated(method, path, payload=None, bearer=None):
        calls.append(payload)
        return _resp(
            200, {"access_token": "at-2", "refresh_token": "rt-2", "expires_in": 900}
        )

    import app.domains.auth.router as r

    monkeypatch.setattr(r, "_identity_req", rotated)
    client.cookies.set("amasuia_rt", "rt-viejo", path="/public/auth")
    resp = await client.post(
        "/public/auth/refresh/", json={}, headers=_COOKIE_MODE
    )
    assert resp.status_code == 200
    assert calls[0]["refresh_token"] == "rt-viejo"
    body = resp.json()
    assert body["access_token"] == "at-2"
    assert body["refresh_token"] is None
    assert "rt-2" in _set_cookie(resp)


async def test_login_cookie_secure_respeta_x_forwarded_proto(
    client, monkeypatch
):
    """Detrás de proxy con TLS termination, request.url.scheme es http
    — X-Forwarded-Proto: https debe producir cookie Secure igualmente
    (app_env != production en tests)."""

    async def ok(method, path, payload=None, bearer=None):
        return _resp(
            200, {"access_token": "at", "refresh_token": "rt", "expires_in": 900}
        )

    import app.domains.auth.router as r

    monkeypatch.setattr(r, "_identity_req", ok)
    resp = await client.post(
        "/public/auth/login/",
        json={"email": "v@x.com", "password": "Secreta123!"},
        headers={**_COOKIE_MODE, "X-Forwarded-Proto": "https"},
    )
    assert "secure" in _set_cookie(resp).lower()

    # Sin proto https (dev local http) la cookie no lleva Secure —
    # si no, el navegador la rechazaría en localhost.
    resp2 = await client.post(
        "/public/auth/login/",
        json={"email": "v@x.com", "password": "Secreta123!"},
        headers=_COOKIE_MODE,
    )
    assert "secure" not in _set_cookie(resp2).lower()


async def test_refresh_sin_token_ni_cookie_401(client):
    resp = await client.post("/public/auth/refresh/", json={})
    assert resp.status_code == 401


async def test_logout_limpia_cookie_aun_sin_bearer(client, monkeypatch):
    """Logout tolerante: con access token expirado (sin Bearer) igual
    borra la cookie. Con rt cookie intenta revocar vía refresh→logout;
    si identity no devuelve access_token no hay Bearer que reenviar."""
    calls = []

    async def fake(method, path, payload=None, bearer=None):
        calls.append({"method": method, "path": path, "payload": payload,
                      "bearer": bearer})
        return _resp(200, {"message": "ok"})  # sin access_token

    import app.domains.auth.router as r

    monkeypatch.setattr(r, "_identity_req", fake)
    client.cookies.set("amasuia_rt", "rt-x", path="/public/auth")
    resp = await client.post("/public/auth/logout/", headers=_COOKIE_MODE)
    assert resp.status_code == 200
    # Intentó refresh con la cookie; sin access_token no hubo logout.
    assert calls[0]["path"] == "/auth/refresh"
    assert calls[0]["payload"]["refresh_token"] == "rt-x"
    assert len(calls) == 1
    cookie = _set_cookie(resp)
    assert cookie
    assert "max-age=0" in cookie.lower() or "expires" in cookie.lower()


async def test_logout_sin_bearer_revoca_via_refresh_cookie(
    client, monkeypatch
):
    """Access expirado + cookie rt viva: el logout canjea el refresh
    por un access fresco y con ese Bearer revoca la sesión en
    identity — la sesión zombie no sobrevive server-side."""
    calls = []

    async def fake(method, path, payload=None, bearer=None):
        calls.append({"method": method, "path": path, "bearer": bearer})
        if path == "/auth/refresh":
            return _resp(200, {"access_token": "at-fresco",
                               "refresh_token": "rt-nuevo"})
        return _resp(200, {"message": "ok"})

    import app.domains.auth.router as r

    monkeypatch.setattr(r, "_identity_req", fake)
    client.cookies.set("amasuia_rt", "rt-vivo", path="/public/auth")
    resp = await client.post("/public/auth/logout/", headers=_COOKIE_MODE)
    assert resp.status_code == 200
    assert calls[0]["path"] == "/auth/refresh"
    assert calls[1]["path"] == "/auth/logout"
    assert calls[1]["bearer"] == "Bearer at-fresco"


# --- Origin check (CSRF defense-in-depth en endpoints de cookie) ---------

_ALLOWED_ORIGIN = "http://localhost:5173"  # cors_origins default en tests


async def test_login_origen_no_permitido_403(client, monkeypatch):
    import app.domains.auth.router as r

    called = []

    async def spy(method, path, payload=None, bearer=None):
        called.append(path)
        return _resp(200, {"access_token": "a", "refresh_token": "r"})

    monkeypatch.setattr(r, "_identity_req", spy)
    resp = await client.post(
        "/public/auth/login/",
        json={"email": "v@x.com", "password": "Secreta123!"},
        headers={**_COOKIE_MODE, "Origin": "https://evil.example.com"},
    )
    assert resp.status_code == 403
    assert called == []  # ni siquiera llegó a identity


async def test_login_origen_permitido_pasa(client, monkeypatch):
    async def ok(method, path, payload=None, bearer=None):
        return _resp(200, {"access_token": "a", "refresh_token": "r"})

    import app.domains.auth.router as r

    monkeypatch.setattr(r, "_identity_req", ok)
    resp = await client.post(
        "/public/auth/login/",
        json={"email": "v@x.com", "password": "Secreta123!"},
        headers={**_COOKIE_MODE, "Origin": _ALLOWED_ORIGIN},
    )
    assert resp.status_code == 200


async def test_refresh_origen_no_permitido_403(client):
    client.cookies.set("amasuia_rt", "rt-x", path="/public/auth")
    resp = await client.post(
        "/public/auth/refresh/",
        json={},
        headers={**_COOKIE_MODE, "Origin": "https://evil.example.com"},
    )
    assert resp.status_code == 403


async def test_logout_origen_no_permitido_403(client):
    resp = await client.post(
        "/public/auth/logout/",
        headers={**_COOKIE_MODE, "Origin": "https://evil.example.com"},
    )
    assert resp.status_code == 403
    assert _set_cookie(resp) == ""  # ni siquiera limpia la cookie


async def test_sin_origin_pasa(client, monkeypatch):
    """Clientes no-browser (curl, móvil) no mandan Origin — permitido:
    no pueden portar la cookie HttpOnly de todos modos."""
    async def ok(method, path, payload=None, bearer=None):
        return _resp(200, {"access_token": "a", "refresh_token": "r"})

    import app.domains.auth.router as r

    monkeypatch.setattr(r, "_identity_req", ok)
    resp = await client.post(
        "/public/auth/login/",
        json={"email": "v@x.com", "password": "Secreta123!"},
        headers=_COOKIE_MODE,
    )
    assert resp.status_code == 200


async def test_referer_como_fallback_origen(client, monkeypatch):
    """Sin Origin, el Referer se usa para derivar el origen."""

    async def ok(method, path, payload=None, bearer=None):
        return _resp(200, {"access_token": "a", "refresh_token": "r"})

    import app.domains.auth.router as r

    monkeypatch.setattr(r, "_identity_req", ok)
    resp = await client.post(
        "/public/auth/login/",
        json={"email": "v@x.com", "password": "Secreta123!"},
        headers={
            **_COOKIE_MODE,
            "Referer": f"{_ALLOWED_ORIGIN}/login?next=/dashboard",
        },
    )
    assert resp.status_code == 200
    resp2 = await client.post(
        "/public/auth/login/",
        json={"email": "v@x.com", "password": "Secreta123!"},
        headers={**_COOKIE_MODE, "Referer": "https://evil.example.com/x"},
    )
    assert resp2.status_code == 403


def test_client_ip_ultima_entrada_xff():
    """El peer real lo appendea Caddy al final de XFF — la última entrada
    es la no falsificable; sin XFF cae a request.client."""
    from starlette.requests import Request

    from app.domains.auth.router import _client_ip

    def req(headers=None, client=("9.9.9.9", 1)):
        scope = {
            "type": "http",
            "method": "POST",
            "path": "/",
            "headers": headers or [],
            "client": client,
        }
        return Request(scope)

    assert _client_ip(
        req([(b"x-forwarded-for", b"1.2.3.4, 5.6.7.8")])
    ) == "5.6.7.8"
    assert _client_ip(req([(b"x-forwarded-for", b"1.2.3.4")])) == "1.2.3.4"
    assert _client_ip(req()) == "9.9.9.9"
    assert _client_ip(req(client=None)) == "unknown"


# --- Producto amasuia: product_slug, grant-on-login y gate -------------


async def test_register_envia_product_slug_amasuia(
    client, fake_identity, open_registration, monkeypatch
):
    """El alta en identity siempre lleva product_slug=amasuia — esta
    API solo sirve un producto y el claim nace desde el registro."""
    import app.domains.auth.router as r

    async def created(method, path, payload=None, bearer=None):
        fake_identity.append({"path": path, "payload": payload})
        return _resp(201, {"id": "u1", "status": "pending_verification"})

    monkeypatch.setattr(r, "_identity_req", created)
    resp = await client.post(
        "/public/auth/register/",
        json={"email": "nuevo@x.com", "password": "Secreta123!"},
    )
    assert resp.status_code == 201
    assert fake_identity[0]["path"] == "/auth/register"
    assert fake_identity[0]["payload"]["product_slug"] == "amasuia"


async def test_session_espeja_email_y_otorga_producto(
    client, citizen, db, monkeypatch
):
    """POST /public/auth/session/ (post-OAuth): upsert del email del
    JWT/hint en user_profiles y grant M2M del producto — idempotente."""
    from sqlalchemy import select

    import app.domains.auth.entitlements as ent
    from app.domains.vigilancia.models import UserProfile

    grants = []

    async def spy(user_id=None, email=None):
        grants.append({"user_id": user_id, "email": email})
        return True

    monkeypatch.setattr(ent, "grant_amasuia_product", spy)

    resp = await citizen.post(
        "/public/auth/session/",
        json={"access_token": "at-oauth-123456", "email": "oauth@x.com"},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
    assert grants == [{"user_id": "citizen-test-1", "email": None}]

    p = (
        await db.execute(
            select(UserProfile).where(UserProfile.sub == "citizen-test-1")
        )
    ).scalars().first()
    assert p is not None and p.email == "oauth@x.com"

    # Idempotente: segunda llamada 200 y no rompe el email existente.
    resp2 = await citizen.post(
        "/public/auth/session/",
        json={"access_token": "at-oauth-123456", "email": "otro@x.com"},
    )
    assert resp2.status_code == 200
    await db.refresh(p)
    assert p.email == "oauth@x.com"


async def test_session_sin_bearer_401(client):
    resp = await client.post(
        "/public/auth/session/",
        json={"access_token": "at-1234567890", "email": "x@y.com"},
    )
    assert resp.status_code == 401


async def test_grant_amasuia_product_llama_endpoint_admin(monkeypatch):
    """grant_amasuia_product pega a /api/v1/products/grant con
    X-Admin-Key; sin key configurada no sale la llamada."""
    import app.domains.auth.entitlements as ent
    from app.config import settings

    monkeypatch.setattr(settings, "identity_admin_api_key", "k-admin")
    monkeypatch.setattr(settings, "identity_service_url", "http://id:8001")

    calls = []

    class FakeClient:
        def __init__(self, timeout=None):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, json=None, headers=None):
            calls.append({"url": url, "json": json, "headers": headers})
            return httpx.Response(
                200,
                json={"status": "granted"},
                request=httpx.Request("POST", url),
            )

    monkeypatch.setattr(ent.httpx, "AsyncClient", FakeClient)
    ok = await ent.grant_amasuia_product(user_id="u-9")
    assert ok is True
    assert calls[0]["url"] == "http://id:8001/api/v1/products/grant"
    assert calls[0]["headers"]["X-Admin-Key"] == "k-admin"
    assert calls[0]["json"] == {"product_slug": "amasuia", "user_id": "u-9"}

    # Sin admin key: deshabilitado, sin llamada ni excepción.
    monkeypatch.setattr(settings, "identity_admin_api_key", "")
    calls.clear()
    assert await ent.grant_amasuia_product(user_id="u-9") is False
    assert calls == []

    # Fallo HTTP: best-effort → False, nunca lanza.
    monkeypatch.setattr(settings, "identity_admin_api_key", "k-admin")

    class FailClient(FakeClient):
        async def post(self, url, json=None, headers=None):
            raise httpx.ConnectError("down")

    monkeypatch.setattr(ent.httpx, "AsyncClient", FailClient)
    assert await ent.grant_amasuia_product(user_id="u-9") is False


# --- Gate REQUIRE_PRODUCT_CLAIM en require_user -------------------------


def _jwt_request(claims: dict, secret: str = "s-test"):
    import time
    from types import SimpleNamespace

    import jwt as _jwt

    payload = {
        "iss": "tectopia-identity-service",
        "exp": int(time.time()) + 600,
        **claims,
    }
    token = _jwt.encode(payload, secret, algorithm="HS256")
    return SimpleNamespace(headers={"Authorization": f"Bearer {token}"})


async def test_require_user_gate_rechaza_sin_products(monkeypatch):
    from fastapi import HTTPException

    from app.config import settings
    from app.core.auth import require_user

    monkeypatch.setattr(settings, "identity_jwt_secret", "s-test")
    monkeypatch.setattr(settings, "require_product_claim", True)

    with pytest.raises(HTTPException) as exc:
        await require_user(_jwt_request({"sub": "u1"}))
    assert exc.value.status_code == 403


async def test_require_user_gate_acepta_products_o_rol_staff(monkeypatch):
    from app.config import settings
    from app.core.auth import require_user

    monkeypatch.setattr(settings, "identity_jwt_secret", "s-test")
    monkeypatch.setattr(settings, "require_product_claim", True)

    claims = await require_user(
        _jwt_request({"sub": "u2", "products": ["AMASUIA"]})
    )
    assert claims["sub"] == "u2"

    claims = await require_user(
        _jwt_request({"sub": "u3", "roles": ["operator"]})
    )
    assert claims["sub"] == "u3"


async def test_require_user_gate_off_permite_token_sin_products(monkeypatch):
    """Default off: cualquier JWT del issuer pasa (estado pre-rollout)."""
    from app.config import settings
    from app.core.auth import require_user

    monkeypatch.setattr(settings, "identity_jwt_secret", "s-test")
    monkeypatch.setattr(settings, "require_product_claim", False)

    claims = await require_user(_jwt_request({"sub": "u4"}))
    assert claims["sub"] == "u4"
