"""Autenticación staff/operador y ciudadano.

- `require_admin`: `X-Admin-API-Key` (ops, sync manual).
- `require_staff`: admin key O JWT staff emitido por identity-service
  (auth-sdk, RS256, JWKS en `identity_jwks_url`). El JWT debe traer
  `iss` = `identity_issuer` y `products` conteniendo "amasuia".
- `require_user`: JWT de ciudadano (mismo issuer; con
  `require_product_claim` exige `products:["amasuia"]` o rol staff).
"""

import asyncio
import hmac

import jwt
from fastapi import Depends, HTTPException, Request
from jwt import PyJWKClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db

_jwks: PyJWKClient | None = None


def _jwks_client() -> PyJWKClient:
    global _jwks
    if _jwks is None:
        _jwks = PyJWKClient(settings.identity_jwks_url, cache_keys=True)
    return _jwks


def _verify_jwt(token: str, *, require_product: bool = False) -> dict:
    # identity-service real firma HS256 con JWT_SECRET compartido;
    # si hay JWKS configurado (RS256) se usa esa vía.
    if settings.identity_jwt_secret:
        claims = jwt.decode(
            token,
            settings.identity_jwt_secret,
            algorithms=["HS256"],
            issuer=settings.identity_issuer,
            options={"require": ["exp", "sub", "iss"]},
        )
    else:
        key = _jwks_client().get_signing_key_from_jwt(token).key
        claims = jwt.decode(
            token,
            key,
            algorithms=["RS256"],
            issuer=settings.identity_issuer,
            options={"require": ["exp", "iat", "sub", "iss"]},
        )
    if require_product:
        products = [p.lower() for p in claims.get("products", [])]
        # Identity-service emite `products` (desplegado 2026-12-17);
        # el fallback por roles queda para staff — un rol staff también
        # acredita acceso al producto.
        roles = {str(r).lower() for r in claims.get("roles", [])}
        if "amasuia" not in products and not roles & STAFF_ROLES:
            raise HTTPException(403, "token sin acceso al producto 'amasuia'")
    return claims


def staff_claims(request: Request) -> dict | None:
    """Claims JWT staff si hay Bearer válido; None si no."""
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return None
    try:
        return _verify_jwt(auth[7:], require_product=True)
    except jwt.PyJWTError as e:
        raise HTTPException(401, f"JWT inválido: {e}") from e


def user_claims(request: Request) -> dict | None:
    """Claims JWT de ciudadano (app móvil); None si no hay Bearer."""
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return None
    try:
        return _verify_jwt(
            auth[7:], require_product=settings.require_product_claim
        )
    except jwt.PyJWTError as e:
        raise HTTPException(401, f"JWT inválido: {e}") from e


async def require_admin(request: Request) -> None:
    key = request.headers.get("X-Admin-API-Key", "")
    expected = settings.admin_api_key
    if not expected or not hmac.compare_digest(key, expected):
        raise HTTPException(status_code=401, detail="autenticación requerida")


async def require_staff(request: Request) -> str:
    """Admin key (dev/ops) o JWT staff con producto amasuia.

    Valida firma+producto Y que el JWT traiga un rol staff real —
    antes solo se exigía `products:["amasuia"]`, así cualquier
    ciudadano autenticado pasaba como "staff" (fail-open en
    /contact/, /ops/metrics/, /evidence/verify/, /authorities/)."""
    key = request.headers.get("X-Admin-API-Key", "")
    if settings.admin_api_key and hmac.compare_digest(key, settings.admin_api_key):
        return "admin-key"
    # El decode puede hacer fetch JWKS (HTTP síncrono) — thread para no
    # bloquear el event loop.
    claims = await asyncio.to_thread(staff_claims, request)
    if not claims:
        raise HTTPException(status_code=401, detail="autenticación requerida")
    if not _roles_of(claims) & STAFF_ROLES:
        raise HTTPException(403, "se requiere rol staff")
    return str(claims.get("sub"))


async def require_platform(request: Request) -> str:
    """Solo roles de plataforma (operador/admin) — excluye autoridad.

    Para datos de operación de plataforma (contactos de la landing,
    métricas ops): la autoridad distrital no debe verlos aunque sí
    pase `require_staff`."""
    key = request.headers.get("X-Admin-API-Key", "")
    if settings.admin_api_key and hmac.compare_digest(key, settings.admin_api_key):
        return "admin-key"
    claims = await asyncio.to_thread(staff_claims, request)
    if not claims:
        raise HTTPException(status_code=401, detail="autenticación requerida")
    if not _roles_of(claims) & PLATFORM_ROLES:
        raise HTTPException(403, "se requiere rol de plataforma")
    return str(claims.get("sub"))


POLICE_ROLES = {"police", "pnp", "autoridad", "serenazgo"}

# Roles RBAC (códigos identity-service) que acreditan acceso staff a la
# plataforma — el JWT real no lleva `products`, lleva estos códigos.
STAFF_ROLES = POLICE_ROLES | {
    "admin",
    "platform_admin",
    "superadmin",
    "amasuia_superadmin",
    "operator",
    "staff",
    "owner",
}

# Roles de plataforma: el operador es procesador de datos bajo
# contrato — ve todo para operar. La AUTORIDAD (police/serenazgo)
# queda restringida a los distritos que declara su JWT y a los
# sitios con consentimiento municipal (N6, doble opt-in real).
#
# T99: `staff`/`owner` NO son plataforma — identity-service los usa a
# nivel organización/miembro y podrían llegar a ciudadanos; quedan en
# STAFF_ROLES (operación con scope por distritos, fail-closed) pero
# jamás en PLATFORM_ROLES (acceso nacional irrestricto).
PLATFORM_ROLES = STAFF_ROLES - POLICE_ROLES - {"staff", "owner"}


class StaffScope:
    """Resolución de alcance institucional para endpoints staff.

    - `actor`: subject del JWT o "admin-key".
    - `districts`: None = plataforma (sin restricción); conjunto de
      ubigeos = autoridad — solo ve sitios con municipal_opt_in y
      incidentes de esos distritos. Vacío = no ve nada (fail closed:
      un JWT de autoridad sin distritos no se "degrada" a acceso
      nacional).
    """

    __slots__ = ("actor", "districts")

    def __init__(self, actor: str, districts: frozenset[str] | None):
        self.actor = actor
        self.districts = districts

    @property
    def restricted(self) -> bool:
        return self.districts is not None


def _claim_districts(claims: dict) -> frozenset[str]:
    raw = (
        claims.get("districts")
        or claims.get("district_codes")
        or claims.get("district")
        or claims.get("district_code")
        or []
    )
    if isinstance(raw, str):
        raw = [raw]
    return frozenset(str(d) for d in raw if d)


def _roles_of(claims: dict) -> frozenset[str]:
    roles = {str(r).lower() for r in claims.get("roles", [])}
    if claims.get("role"):
        roles.add(str(claims["role"]).lower())
    return frozenset(roles)


async def _resolve_scope(
    request: Request, db: AsyncSession | None = None
) -> tuple[StaffScope, frozenset[str]]:
    key = request.headers.get("X-Admin-API-Key", "")
    if settings.admin_api_key and hmac.compare_digest(key, settings.admin_api_key):
        return StaffScope("admin-key", None), frozenset()
    claims = await asyncio.to_thread(staff_claims, request)
    if not claims:
        raise HTTPException(401, "autenticación requerida")
    roles = _roles_of(claims)
    sub = str(claims.get("sub"))
    if roles & PLATFORM_ROLES:
        return StaffScope(sub, None), roles
    districts = _claim_districts(claims)
    if db is not None:
        # Jurisdicción asignada en BD — identity-service no emite el
        # claim `districts`; sin esta unión toda autoridad quedaba
        # fail-closed viendo la plataforma vacía.
        from app.domains.vigilancia.models import StaffDistrict

        rows = (
            (
                await db.execute(
                    select(StaffDistrict.district_code).where(
                        StaffDistrict.user_sub == sub
                    )
                )
            )
            .scalars()
            .all()
        )
        districts = districts | frozenset(rows)
    return StaffScope(sub, districts), roles


async def staff_scope(
    request: Request, db: AsyncSession = Depends(get_db)
) -> StaffScope:
    """Scope staff para endpoints operativos (incidentes, cámaras,
    evidencia). Admin-key y roles de plataforma → sin restricción;
    roles de autoridad → distritos del JWT + asignados en BD."""
    scope, _ = await _resolve_scope(request, db)
    return scope


async def police_scope(
    request: Request, db: AsyncSession = Depends(get_db)
) -> StaffScope:
    """Scope para endpoints de evidencia que solo la autoridad toca:
    plataforma pasa sin restricción; rol policial pasa con sus
    distritos; cualquier otro JWT staff no basta (403)."""
    scope, roles = await _resolve_scope(request, db)
    if scope.districts is None:
        return scope
    if not roles & POLICE_ROLES:
        raise HTTPException(403, "se requiere rol de autoridad")
    return scope


async def require_police(request: Request) -> str:
    """Staff con rol de autoridad (T35): admin key o JWT con rol police.

    Los clips/PDF de evidencia solo los descarga personal de autoridad —
    operadores y técnicos ven metadatos, no el binario (R12, N7).
    El claim se lee de `roles` (lista) o `role` (string) del JWT.
    Decodifica el JWT una sola vez (require_staff lo hacía de nuevo).
    """
    key = request.headers.get("X-Admin-API-Key", "")
    if settings.admin_api_key and hmac.compare_digest(key, settings.admin_api_key):
        return "admin-key"
    claims = await asyncio.to_thread(staff_claims, request)
    if not claims:
        raise HTTPException(401, "autenticación requerida")
    roles = {str(r).lower() for r in claims.get("roles", [])}
    if claims.get("role"):
        roles.add(str(claims["role"]).lower())
    if not roles & POLICE_ROLES:
        raise HTTPException(403, "se requiere rol de autoridad")
    return str(claims.get("sub"))


async def require_user(request: Request) -> dict:
    """JWT de ciudadano (app). Devuelve claims."""
    claims = await asyncio.to_thread(user_claims, request)
    if not claims:
        raise HTTPException(status_code=401, detail="autenticación requerida")
    return claims


async def require_active_user(
    request: Request, db: AsyncSession = Depends(get_db)
) -> dict:
    """require_user + suspensión de dominio (T99/R43): si el perfil
    está `suspended` el ciudadano no puede ejecutar acciones sensibles.
    La revocación de sesión sigue siendo trabajo de identity-service —
    esto es el corte local fail-closed."""
    claims = await require_user(request)
    from app.domains.vigilancia.models import UserProfile

    sub = str(claims.get("sub"))
    status = await db.scalar(select(UserProfile.status).where(UserProfile.sub == sub))
    if status == "suspended":
        raise HTTPException(403, "cuenta suspendida")
    return claims


async def require_registration_admin(
    claims: dict = Depends(require_active_user),
) -> str:
    """Solo administradores activos pueden cambiar el registro público."""
    allowed = {"admin", "platform_admin", "superadmin", "amasuia_superadmin"}
    if not _roles_of(claims) & allowed:
        raise HTTPException(403, "se requiere administrador de plataforma")
    return str(claims["sub"])


async def get_actor_sub(request: Request) -> str:
    if settings.admin_api_key and hmac.compare_digest(
        request.headers.get("X-Admin-API-Key") or "", settings.admin_api_key
    ):
        return "admin-key"
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        claims = user_claims(request)
        if claims:
            return str(claims.get("sub"))
    # Sin credenciales válidas: nunca devolver un actor por defecto —
    # el caller (require_admin ya validó) recibe "unknown" explícito.
    return "unknown"


async def admin_db(
    request: Request, db: AsyncSession = Depends(get_db)
) -> tuple[AsyncSession, str]:
    await require_admin(request)
    return db, await get_actor_sub(request)


def verify_staff_token(token: str) -> dict | None:
    """Valida un token staff para canales sin Request (WebSocket).

    Acepta la admin key (dev/ops) o un JWT con el producto 'amasuia'.
    Devuelve los claims o None si inválido — el caller decide el cierre.
    """
    if settings.admin_api_key and hmac.compare_digest(token, settings.admin_api_key):
        return {"sub": "admin-key"}
    try:
        return _verify_jwt(token, require_product=True)
    except (jwt.PyJWTError, HTTPException):
        return None
