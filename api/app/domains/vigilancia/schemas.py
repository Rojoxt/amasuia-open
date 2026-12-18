"""Schemas públicos del dominio vigilancia."""

from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.config import settings


def _check_lat(v: float | None) -> float | None:
    # La geocerca vive en settings — un despliegue fuera de Perú la
    # ajusta por env en vez de forkear los schemas.
    if v is not None and not (settings.geo_min_lat <= v <= settings.geo_max_lat):
        raise ValueError("latitud fuera de la geocerca del despliegue")
    return v


def _check_lon(v: float | None) -> float | None:
    if v is not None and not (settings.geo_min_lon <= v <= settings.geo_max_lon):
        raise ValueError("longitud fuera de la geocerca del despliegue")
    return v


class SiteIn(BaseModel):
    name: str = Field(min_length=3, max_length=200)
    type: str = Field(default="home", pattern="^(home|business|municipal)$")
    lat: float | None = None
    lon: float | None = None
    district_code: str | None = Field(None, pattern=r"^\d{6}$")
    municipal_opt_in: bool = False
    contact_phone: str | None = Field(None, max_length=20)

    _lat_ok = field_validator("lat")(_check_lat)
    _lon_ok = field_validator("lon")(_check_lon)


class SiteUpdateIn(BaseModel):
    """PATCH parcial del sitio — solo campos que el owner puede tocar."""

    name: str | None = Field(None, min_length=3, max_length=200)
    contact_phone: str | None = Field(None, max_length=20)
    # T34: pubkey X25519 del ciudadano — al setearla, el edge cifra la
    # evidencia nueva para esa clave (la nube solo ve ciphertext).
    evidence_pubkey: str | None = Field(None, pattern=r"^[0-9a-fA-F]{64}$")


class AgentRegisterIn(BaseModel):
    kind: str = Field(default="box", pattern="^(box|dhop|heop)$")
    model: str | None = Field(None, max_length=80)
    serial: str | None = Field(None, max_length=80)
    caps: dict | None = None


class OnboardingIn(BaseModel):
    """Alta "cámara primero" (lazy signup): cuenta + sitio + agente en
    una sola llamada pública.

    El ciudadano no pasa por /registro ni por MiCuenta — el wizard del
    landing llama aquí una vez. La cuenta queda pending_verification
    en identity, pero el device_key del agente no depende del JWT: el
    edge puede quedar instalado y reportando desde antes de verificar
    el correo.
    """

    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=200)
    phone: str | None = Field(None, max_length=20)
    site_name: str = Field(min_length=3, max_length=200)
    site_type: str = Field(default="home", pattern="^(home|business)$")
    lat: float | None = None
    lon: float | None = None
    district_code: str | None = Field(None, pattern=r"^\d{6}$")
    municipal_opt_in: bool = False
    agent_kind: str = Field(default="box", pattern="^(box|dhop|heop)$")

    _lat_ok = field_validator("lat")(_check_lat)
    _lon_ok = field_validator("lon")(_check_lon)


class CameraRegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    brand: str | None = Field(None, max_length=60)
    model: str | None = Field(None, max_length=80)
    stream_url: str | None = Field(None, max_length=500)
    zone_hint: str | None = Field(None, max_length=120)
    has_audio: bool = False
    channel: int | None = Field(None, ge=1, le=64)
    lat: float | None = None
    lon: float | None = None
    # Geo-IA spec B1: orientación para handoff FOV-aware
    azimuth_deg: float | None = Field(None, ge=0, lt=360)
    fov_deg: float | None = Field(None, gt=0, le=180)
    coverage_m: float | None = Field(None, gt=0, le=500)
    altitude_m: float | None = Field(None, ge=0, le=200)

    _lat_ok = field_validator("lat")(_check_lat)
    _lon_ok = field_validator("lon")(_check_lon)


class CameraBulkIn(BaseModel):
    """Varias cámaras en una sola llamada — onboarding tras el sondeo
    de canales XVR (T68): el agente encuentra N señales activas y la
    UI las registra juntas en vez de N requests."""

    items: list[CameraRegisterIn] = Field(min_length=1, max_length=32)


class MobileCameraRegisterIn(BaseModel):
    """Wizard de la app móvil: si el ciudadano no tiene sitio se crea
    uno implícito con las coords de la cámara (R3/R20). Antes era un
    `dict` crudo sin validación — is_public quedaba truthy-able y las
    coords sin geocerca."""

    name: str | None = Field(None, max_length=200)
    site_name: str | None = Field(None, max_length=200)
    brand: str | None = Field(None, max_length=60)
    model: str | None = Field(None, max_length=80)
    stream_url: str | None = Field(None, max_length=500)
    latitude: float | None = None
    longitude: float | None = None
    district_code: str | None = Field(None, pattern=r"^\d{6}$")
    audio_enabled: bool | None = None
    has_audio: bool | None = None
    detection_sensitivity: float | None = Field(None, ge=0.0, le=1.0)
    metadata: dict | None = None

    _lat_ok = field_validator("latitude")(_check_lat)
    _lon_ok = field_validator("longitude")(_check_lon)


class CameraPatchIn(BaseModel):
    """PATCH parcial de cámara — solo campos que el owner puede tocar.
    Antes `body: dict`: cualquier truthy entraba a is_public."""

    name: str | None = Field(None, min_length=2, max_length=200)
    zone_hint: str | None = Field(None, max_length=120)
    is_public: bool | None = None
    # R41: opt-in para responder solicitudes de evidencia on-demand.
    assist_reports: bool | None = None
    # Geo-IA spec B1: orientación editable por el owner desde el mapa
    azimuth_deg: float | None = Field(None, ge=0, lt=360)
    fov_deg: float | None = Field(None, gt=0, le=180)
    coverage_m: float | None = Field(None, gt=0, le=500)
    altitude_m: float | None = Field(None, ge=0, le=200)
    stream_main: str | None = Field(None, max_length=500)
    detection_sensitivity: float | None = Field(None, ge=0.0, le=1.0)
    metadata: dict | None = None
    latitude: float | None = None
    longitude: float | None = None

    _lat_ok = field_validator("latitude")(_check_lat)
    _lon_ok = field_validator("longitude")(_check_lon)


class ProfilePatchIn(BaseModel):
    """Datos editables del usuario — vecino y autoridad comparten el
    mismo endpoint (require_user cubre cualquier JWT válido)."""

    display_name: str | None = Field(None, min_length=2, max_length=200)
    phone: str | None = Field(None, max_length=30)
    # T34: pubkey X25519 del usuario — la autoridad publica la suya
    # para recibir access_grants (content-keys re-envueltas).
    pubkey: str | None = Field(None, pattern=r"^[0-9a-fA-F]{64}$")


class EventIn(BaseModel):
    """Evento reportado por un agente edge (ya verificado por IA local)."""

    camera_id: int
    ts: datetime
    source: str = Field(
        pattern="^(motion|ivs|isapi|pullpoint|audio|audio_fused|poll|push|signal_lost|signal_restored)$"
    )
    objects: list[dict] | None = None
    audio_hits: list[dict] | None = None
    snapshot_b64: str | None = None  # snapshot JPEG en base64 (dev/piloto)
    severity_tentative: str = Field(default="low", pattern="^(low|med|high|critical)$")
    signature_sha256: str | None = Field(None, max_length=64)
    signature_ed25519: str | None = Field(None, max_length=128)
    # T34 E2E: cuando el sitio tiene evidence_pubkey, snapshot_b64 es
    # ciphertext (XSalsa20-Poly1305). wrapped_keys = {etiqueta: hex} —
    # content-key envuelta con SealedBox por destinatario.
    enc_scheme: str | None = Field(None, max_length=32)
    wrapped_keys: dict | None = None


class EventBatchIn(BaseModel):
    events: list[EventIn] = Field(min_length=1, max_length=100)


class GrantItemIn(BaseModel):
    """Una content-key de evento re-envuelta al grantee (T34)."""

    event_id: int
    wrapped_key: str = Field(min_length=64, max_length=512)


class GrantBatchIn(BaseModel):
    """Alta de grants: destinatario + content-keys envueltas con su
    pubkey. La envoltura se produce client-side — la API nunca ve la
    content-key en claro."""

    grantee_sub: str = Field(min_length=8, max_length=128)
    items: list[GrantItemIn] = Field(min_length=1, max_length=50)


class ContactIn(BaseModel):
    """Lead del formulario público de la landing."""

    nombre: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=200)
    telefono: str | None = Field(None, max_length=30)
    organizacion: str | None = Field(None, max_length=200)
    mensaje: str | None = Field(None, max_length=2000)


class IncidentResolveIn(BaseModel):
    resolution: str = Field(default="resolved", pattern="^(resolved|false_positive)$")
    note: str | None = Field(None, max_length=1000)
