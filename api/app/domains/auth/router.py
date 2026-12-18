"""Proxy público de auth → identity-service (patrón fen-api A11).

El login del ciudadano/staff no debe exponer identity-service al navegador.
La validación del JWT (HS256 secreto compartido + roles staff) la hace
`require_user`/`require_staff` en cada endpoint.

Todos los endpoints de ciclo de vida (registro, verificación de email,
reset de contraseña, refresh, logout real con revocación de sesión y
cambio de contraseña) ya existen en identity-service — este router solo
los proxifica con rate-limits propios.

Rate limit login: 5 intentos / 10 min por IP (anti fuerza-bruta).
Registro/reset: 5 / hora por IP (anti abuso de envíos).
"""

import logging

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, StrictBool
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.auth import require_registration_admin, require_user
from app.core.ratelimit import allowed
from app.database import get_db
from app.domains.vigilancia.models import AuditLog, PublicRegistration, UserProfile

log = logging.getLogger(__name__)


log = logging.getLogger(__name__)
router = APIRouter(prefix="/public/auth", tags=["auth"])

_TIMEOUT = 10.0


def _client_ip(request: Request) -> str:
    """IP real del cliente detrás de Caddy.

    Caddy appendea el peer que la contactó al final de X-Forwarded-For —
    esa última entrada no la puede falsificar el cliente (las anteriores
    sí pueden venir spoofeadas). `request.client.host` aquí es la IP del
    proxy dentro de Docker, lo que convertía el rate-limit por IP en un
    bucket GLOBAL (todos compartían 172.18.0.x → 429 tras 5 intentos
    acumulados entre todos los visitantes).
    """
    fwd = (request.headers.get("x-forwarded-for") or "").split(",")
    ip = fwd[-1].strip()
    if ip:
        return ip
    return request.client.host if request.client else "unknown"


class LoginIn(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=200)


class RegisterIn(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=200)
    phone: str | None = Field(None, max_length=20)


class TokenIn(BaseModel):
    token: str = Field(min_length=10, max_length=500)


class PasswordResetIn(BaseModel):
    email: str = Field(min_length=5, max_length=254)


class PasswordResetConfirmIn(BaseModel):
    token: str = Field(min_length=10, max_length=500)
    new_password: str = Field(min_length=8, max_length=200)


class SessionIn(BaseModel):
    # El frontend lo llama best-effort tras OAuth: access_token del
    # fragment y email como hint (el claim email manda cuando existe).
    access_token: str = Field(min_length=10, max_length=4000)
    email: str | None = Field(None, max_length=254)


class RefreshIn(BaseModel):
    # Opcional en modo cookie: el refresh token viaja en la cookie
    # HttpOnly `amasuia_rt` y el body puede venir vacío.
    refresh_token: str | None = Field(None, min_length=10, max_length=2000)


class PasswordChangeIn(BaseModel):
    current_password: str = Field(min_length=8, max_length=200)
    new_password: str = Field(min_length=8, max_length=200)
    revoke_other_sessions: bool = True


def _identity_url(path: str) -> str:
    return f"{settings.identity_service_url.rstrip('/')}/api/v1{path}"


async def _identity_req(
    method: str,
    path: str,
    payload: dict | None = None,
    bearer: str | None = None,
) -> httpx.Response:
    """Llamada única a identity-service — los tests la monkeypatchean."""
    headers = {"Authorization": bearer} if bearer else {}
    async with httpx.AsyncClient(timeout=_TIMEOUT) as c:
        return await c.request(
            method, _identity_url(path), json=payload, headers=headers
        )


def _bearer(request: Request) -> str:
    return request.headers.get("Authorization", "")


def _passthrough(resp: httpx.Response, *, ok=(200, 201)) -> dict:
    """Traduce la respuesta de identity a la del proxy.

    Mantiene el código real para 4xx (el frontend traduce con copy
    amigable) y colapsa lo inesperado a 502.
    """
    if resp.status_code in ok:
        return resp.json()
    try:
        detail = resp.json()
    except ValueError:
        detail = resp.text[:200]
    if resp.status_code in (400, 401, 403, 404, 409, 422, 423, 429):
        raise HTTPException(resp.status_code, detail)
    raise HTTPException(502, f"identity-service: HTTP {resp.status_code}")


async def _call(
    path: str,
    payload: dict | None,
    bearer: str | None = None,
    method: str = "POST",
    ok: tuple = (200, 201),
) -> dict:
    try:
        resp = await _identity_req(method, path, payload, bearer)
    except httpx.HTTPError as e:
        raise HTTPException(502, "identity-service no disponible") from e
    return _passthrough(resp, ok=ok)


# --- Sesión por cookie HttpOnly (web) -------------------------------------
#
# Patrón BFF: el navegador nunca ve el refresh token. Login/refresh con el
# header `X-Auth-Mode: cookie` (solo lo envía amasuia-web) setean la cookie
# `amasuia_rt` y omiten `refresh_token` del body; el access token sigue
# yendo en el body porque la SPA lo guarda solo en memoria (Zustand) y lo
# usa como Bearer para API + WebSocket. Clientes sin el header (app móvil,
# scripts) reciben ambos tokens como antes.
#
# La cookie se restringe a Path=/public/auth: solo viaja a los endpoints
# que la necesitan (refresh/logout) — no contamina cada request del API.

RT_COOKIE = "amasuia_rt"
RT_COOKIE_PATH = "/public/auth"
RT_COOKIE_MAX_AGE = 30 * 24 * 3600  # 30 días — identity rota por sesión


def _cookie_secure(request: Request) -> bool:
    """Secure cuando el cliente habla HTTPS de verdad.

    Detrás de proxy/ALB con TLS termination `request.url.scheme` es
    http — hay que mirar X-Forwarded-Proto. En production se fuerza
    Secure siempre (el edge solo sirve HTTPS); en dev local http las
    cookies funcionan sin Secure."""
    if settings.app_env == "production":
        return True
    proto = request.headers.get("x-forwarded-proto", "")
    return request.url.scheme == "https" or proto == "https"


def _set_rt_cookie(response: Response, request: Request, refresh_token: str) -> None:
    response.set_cookie(
        RT_COOKIE,
        refresh_token,
        max_age=RT_COOKIE_MAX_AGE,
        path=RT_COOKIE_PATH,
        httponly=True,
        secure=_cookie_secure(request),
        samesite="lax",
    )


def _clear_rt_cookie(response: Response, request: Request) -> None:
    response.delete_cookie(
        RT_COOKIE,
        path=RT_COOKIE_PATH,
        httponly=True,
        secure=_cookie_secure(request),
        samesite="lax",
    )


def _rt_from_cookie(request: Request) -> str | None:
    return request.cookies.get(RT_COOKIE)


def _is_cookie_mode(request: Request) -> bool:
    return request.headers.get("X-Auth-Mode", "").lower() == "cookie"


def _request_origin(request: Request) -> str | None:
    """Origen del browser: header Origin, o scheme://netloc del
    Referer como fallback (navegadores antiguos)."""
    from urllib.parse import urlparse

    origin = request.headers.get("origin")
    if origin:
        return origin
    ref = request.headers.get("referer")
    if ref:
        p = urlparse(ref)
        if p.scheme and p.netloc:
            return f"{p.scheme}://{p.netloc}"
    return None


def _origin_is_allowed(request: Request) -> bool:
    """CSRF defense-in-depth para los endpoints que leen/escriben la
    cookie de sesión. SameSite=Lax ya bloquea POST cross-site, pero si
    un browser manda Origin/Referer debe ser un origen permitido —
    un POST cross-site con credenciales queda rechazado aunque la
    cookie viajara. Clientes no-browser (curl, móvil) no mandan
    Origin → se les deja pasar (no pueden portar una cookie HttpOnly
    de todos modos)."""
    from urllib.parse import urlparse

    origin = _request_origin(request)
    if origin is None:
        return True
    try:
        o = urlparse(origin)
        allowed = {(urlparse(a).scheme, urlparse(a).netloc)
                   for a in settings.cors_origin_list()}
        return (o.scheme, o.netloc) in allowed
    except ValueError:
        return False


def _require_allowed_origin(request: Request) -> None:
    if not _origin_is_allowed(request):
        raise HTTPException(403, "origen no permitido")


@router.post("/login/")
async def login(body: LoginIn, request: Request, response: Response) -> dict:
    _require_allowed_origin(request)
    ip = _client_ip(request)
    if not await allowed(f"amasuia:rl:login:{ip}", limit=5, window_s=600):
        raise HTTPException(429, "demasiados intentos de login")

    data = await _call("/auth/login", {"email": body.email, "password": body.password})
    # El JWT de identity no siempre trae claim `email` — aquí sí lo
    # tenemos en claro: persistirlo como fallback de solo lectura.
    # Best-effort: nunca bloquea el login.
    token = data.get("access_token")
    if token:
        try:
            import jwt as _jwt

            from app.database import SessionLocal

            sub = _jwt.decode(
                token, options={"verify_signature": False}
            ).get("sub")
            if sub:
                async with SessionLocal() as db:
                    p = (
                        await db.execute(
                            select(UserProfile).where(
                                UserProfile.sub == str(sub)
                            )
                        )
                    ).scalars().first()
                    if p is None:
                        db.add(UserProfile(sub=str(sub), email=body.email))
                    elif not p.email:
                        p.email = body.email
                    await db.commit()
            if sub:
                # Grant silencioso: el PRÓXIMO token (refresh) ya trae
                # products:["amasuia"]. Best-effort — nunca rompe login.
                from app.domains.auth.entitlements import grant_amasuia_product

                await grant_amasuia_product(user_id=str(sub))
        except Exception as e:
            log.debug("login: %s", e)
    cookie_mode = _is_cookie_mode(request)
    refresh_token = data.get("refresh_token")
    if cookie_mode and refresh_token:
        _set_rt_cookie(response, request, refresh_token)
    return {
        "access_token": data.get("access_token"),
        # En modo cookie el refresh viaja HttpOnly — el body no lo expone.
        "refresh_token": None if cookie_mode else refresh_token,
        "token_type": data.get("token_type", "Bearer"),
        "expires_in": data.get("expires_in"),
        "mfa_required": data.get("mfa_required", False),
        "user": data.get("user"),
        "auth_mode": "cookie" if cookie_mode else "token",
    }


class RegistrationPolicy(BaseModel):
    enabled: StrictBool


async def registration_enabled(db: AsyncSession) -> bool:
    return await db.scalar(
        select(PublicRegistration.enabled).where(PublicRegistration.id == 1)
    ) is True


@router.get("/registration/")
async def registration_status(
    response: Response, db: AsyncSession = Depends(get_db)
) -> RegistrationPolicy:
    response.headers["Cache-Control"] = "no-store"
    return RegistrationPolicy(enabled=await registration_enabled(db))


@router.patch("/registration/")
async def update_registration(
    body: RegistrationPolicy,
    actor: str = Depends(require_registration_admin),
    db: AsyncSession = Depends(get_db),
) -> RegistrationPolicy:
    stmt = insert(PublicRegistration).values(id=1, enabled=body.enabled)
    await db.execute(
        stmt.on_conflict_do_update(
            index_elements=["id"], set_={"enabled": body.enabled}
        )
    )
    db.add(
        AuditLog(
            actor_user_id=actor,
            action="config_change",
            resource="public_registration",
            detail={"enabled": body.enabled},
        )
    )
    await db.commit()
    return body


@router.post("/register/", status_code=201)
async def register(
    body: RegisterIn, request: Request, db: AsyncSession = Depends(get_db)
) -> dict:
    """Alta de ciudadano. Identity marca la cuenta pendiente de
    verificación de email — el login queda bloqueado hasta verificar."""
    if not await registration_enabled(db):
        raise HTTPException(403, "registration_closed")
    ip = _client_ip(request)
    if not await allowed(f"amasuia:rl:register:{ip}", limit=5, window_s=3600):
        raise HTTPException(429, "demasiados registros — intenta más tarde")

    payload: dict = {
        "email": body.email,
        "password": body.password,
        # Esta API solo sirve amasuia: toda cuenta nueva recibe el
        # producto desde el alta (claim `products` en el JWT).
        "product_slug": "amasuia",
    }
    if body.phone:
        payload["phone"] = body.phone
    return await _call("/auth/register", payload, ok=(201,))


@router.post("/verify-email/")
async def verify_email(body: TokenIn) -> dict:
    return await _call("/auth/verify-email", {"token": body.token})


@router.post("/password-reset/")
async def password_reset(body: PasswordResetIn, request: Request) -> dict:
    """Solicita correo de recuperación. Identity responde 200 aunque el
    email no exista (anti-enumeración) — propagamos tal cual."""
    ip = _client_ip(request)
    if not await allowed(f"amasuia:rl:pwreset:{ip}", limit=5, window_s=3600):
        raise HTTPException(429, "demasiadas solicitudes — intenta más tarde")
    return await _call("/auth/password-reset", {"email": body.email})


@router.post("/password-reset/confirm/")
async def password_reset_confirm(body: PasswordResetConfirmIn) -> dict:
    """Aplica el token del correo + nueva contraseña. Identity invalida
    todas las sesiones activas al confirmar."""
    return await _call(
        "/auth/password-reset/confirm",
        {"token": body.token, "new_password": body.new_password},
    )


@router.post("/refresh/")
async def refresh(
    body: RefreshIn, request: Request, response: Response
) -> dict:
    """Rota el par access/refresh (RTR en identity — el refresh viejo
    queda inválido y su reuso revoca la familia completa).

    Acepta el refresh token por body (app móvil / modo token) o por la
    cookie HttpOnly `amasuia_rt` (web). En modo cookie la respuesta
    omite `refresh_token` y rota la cookie si identity emitió uno nuevo.
    """
    _require_allowed_origin(request)
    ip = _client_ip(request)
    if not await allowed(f"amasuia:rl:refresh:{ip}", limit=30, window_s=60):
        raise HTTPException(429, "demasiados refrescos")
    refresh_token = body.refresh_token or _rt_from_cookie(request)
    if not refresh_token:
        raise HTTPException(401, "sesión expirada — inicia sesión de nuevo")
    data = await _call(
        "/auth/refresh", {"refresh_token": refresh_token}
    )
    cookie_mode = _is_cookie_mode(request) or body.refresh_token is None
    new_rt = data.get("refresh_token")
    if cookie_mode and new_rt:
        _set_rt_cookie(response, request, new_rt)
    return {
        "access_token": data.get("access_token"),
        "refresh_token": None if cookie_mode else new_rt,
        "token_type": data.get("token_type", "Bearer"),
        "expires_in": data.get("expires_in"),
        "auth_mode": "cookie" if cookie_mode else "token",
    }


@router.post("/logout/")
async def logout(request: Request, response: Response) -> dict:
    """Revocación real: reenvía el Bearer a identity `/auth/logout`, que
    elimina la sesión — el refresh token muere y (con session-check) el
    access token deja de validar en los servicios que consultan el store.

    Sin Bearer pero con cookie `amasuia_rt` (access expirado — caso
    típico del logout tardío): canjea la cookie por un access token
    fresco vía /auth/refresh y con ese Bearer revoca la sesión en
    identity — cierra el gap de "sesión zombie" que antes solo borraba
    la cookie local sin matar el refresh server-side.

    Tolerante a fallos: el logout local siempre debe completarse — se
    limpia la cookie `amasuia_rt` y la revación en identity es
    best-effort. Si identity no responde devolvemos ok igual.
    """
    _require_allowed_origin(request)
    bearer = _bearer(request)
    if not bearer:
        rt = _rt_from_cookie(request)
        if rt:
            try:
                resp = await _identity_req(
                    "POST", "/auth/refresh", {"refresh_token": rt}
                )
                if resp.status_code == 200:
                    at = resp.json().get("access_token")
                    if at:
                        bearer = f"Bearer {at}"
            except (httpx.HTTPError, ValueError):
                pass
    if bearer:
        try:
            await _identity_req("POST", "/auth/logout", None, bearer)
        except (httpx.HTTPError, HTTPException):
            pass
    _clear_rt_cookie(response, request)
    return {"status": "ok"}


@router.post("/password-change/")
async def password_change(
    body: PasswordChangeIn,
    request: Request,
    _: dict = Depends(require_user),
) -> dict:
    """Cambio de contraseña autenticado (conoce la actual)."""
    return await _call(
        "/auth/password-change",
        {
            "current_password": body.current_password,
            "new_password": body.new_password,
            "revoke_other_sessions": body.revoke_other_sessions,
        },
        _bearer(request),
    )


@router.post("/session/")
async def session(
    body: SessionIn,
    claims: dict = Depends(require_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Post-login OAuth: espeja email en user_profiles y otorga el
    producto amasuia en identity para que el próximo refresh ya traiga
    `products:["amasuia"]`. Idempotente — 200 siempre que el JWT valide.
    """
    sub = str(claims.get("sub"))
    email = claims.get("email") or body.email
    if email:
        p = (
            await db.execute(select(UserProfile).where(UserProfile.sub == sub))
        ).scalars().first()
        if p is None:
            db.add(UserProfile(sub=sub, email=email))
        elif not p.email:
            p.email = email
        await db.commit()
    from app.domains.auth.entitlements import grant_amasuia_product

    await grant_amasuia_product(user_id=sub)
    return {"status": "ok"}


@router.get("/sessions/")
async def sessions(request: Request, _: dict = Depends(require_user)) -> list | dict:
    """Sesiones/dispositivos activos del usuario en identity-service."""
    try:
        resp = await _identity_req("GET", "/sessions", None, _bearer(request))
    except httpx.HTTPError as e:
        raise HTTPException(502, "identity-service no disponible") from e
    if resp.status_code != 200:
        raise HTTPException(resp.status_code, resp.text[:200])
    return resp.json()


@router.delete("/sessions/{session_id}")
async def revoke_session(
    session_id: str,
    request: Request,
    _: dict = Depends(require_user),
) -> dict:
    """Cierra una sesión/dispositivo específico ("cerré sesión en el
    cibercafé")."""
    try:
        resp = await _identity_req(
            "DELETE", f"/sessions/{session_id}", None, _bearer(request)
        )
    except httpx.HTTPError as e:
        raise HTTPException(502, "identity-service no disponible") from e
    return _passthrough(resp, ok=(200, 204))


@router.get("/profile/")
async def profile(
    claims: dict = Depends(require_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Perfil del ciudadano autenticado.

    El JWT no siempre trae claim `email` — fallback al email que
    login persistió en user_profiles (identity-service sigue siendo
    la fuente de verdad; esto es solo espejo de lectura).
    """
    email = claims.get("email")
    if not email:
        email = await db.scalar(
            select(UserProfile.email).where(
                UserProfile.sub == str(claims.get("sub"))
            )
        )
    return {
        "sub": claims.get("sub"),
        "email": email,
        "username": claims.get("preferred_username") or email,
        "first_name": claims.get("given_name") or claims.get("name"),
        "last_name": claims.get("family_name"),
        "products": claims.get("products", []),
        "iss": claims.get("iss"),
    }
