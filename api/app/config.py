"""Configuración por variables de entorno (pydantic-settings)."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # OTA del edge (T12): manifiesto del último paquete firmado.
    # Si `ota_manifest_key` existe en storage (ota/manifest.yaml +
    # .sig Ed25519 sobre "version|url|sha256|mandatory"), tiene
    # precedencia sobre estas vars y el endpoint expone `signature`
    # para que el edge verifique end-to-end.
    ota_version: str = "1.0.0"
    ota_url: str = ""
    ota_sha256: str = ""
    ota_mandatory: bool = False
    ota_manifest_key: str = "ota/manifest.yaml"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    app_name: str = "amasuia-api"
    e2e_policy_pilot_site_id: int = Field(default=0, ge=0)

    # Postgres/PostGIS (asyncpg)
    database_url: str = "postgresql+asyncpg://amasuia:amasuia@localhost:5443/amasuia"

    # Redis (pub/sub realtime, dedup de eventos)
    redis_url: str = "redis://localhost:6393/0"

    # comms-gateway (alertas WhatsApp/SMS a ciudadanos)
    comms_gateway_url: str = "http://localhost:8095"
    comms_gateway_api_key: str = "dev-gateway-key"
    comms_profile_key: str = "amasuia_whatsapp"
    whatsapp_link_number: str = "5116452087"
    # Token M2M que comms-gateway envía como X-Service-Token al
    # despachar mensajes entrantes (custom_webhooks.service_token
    # del perfil en DynamoDB). Vacío = endpoint inbound deshabilitado.
    comms_inbound_token: str = ""
    # Alertas internas de flota (ops): WhatsApps del equipo AmasuIA que
    # reciben los issues críticos del watchdog (edge offline >1h, edge
    # desvinculado, evidencia en riesgo) — separados por coma.
    # Vacío = alertas internas deshabilitadas (el owner sigue avisado).
    staff_alert_phones: str = ""

    # media-gateway (Tectopia): OCR de documentos (verificación L3),
    # STT de notas de voz ciudadanas. Vacío = funciones deshabilitadas
    # (fail-soft: la evidencia/el reporte no se pierden sin transcripción).
    location_geocode_key: str = ""
    media_gateway_url: str = ""
    media_gateway_api_key: str = ""
    # referrals-service (Tectopia): growth loop R44 — vacío = deshabilitado
    referrals_service_url: str = ""
    referrals_api_key: str = ""
    # reniec-gateway (Tectopia): consulta DNI para autocomplete de la
    # verificación documental. Vacío = endpoint deshabilitado (503
    # fail-closed — sin clave M2M nunca se improvisa consulta).
    reniec_gateway_url: str = ""
    reniec_gateway_api_key: str = ""
    # Tenant context canónico (ADR-0004) en llamadas M2M a shared
    # services — X-Organization-ID / X-Product-ID / X-Request-ID.
    tectopia_org_id: str = "amasuia"
    tectopia_product_id: str = "amasuia"

    # agent-runtime (Tectopia): PolicIA — asistente WhatsApp. Vacío =
    # session router deshabilitado; el inbound sigue el flujo pasivo.
    agent_runtime_url: str = ""
    # Token M2M que agent-runtime envía como X-Service-Token a
    # /vigilancia/agent/* (mismo valor que AMASUIA_SERVICE_TOKEN del
    # lado agent-runtime). Comparte el secreto, no el del inbound.
    agent_service_token: str = ""
    # Credencial M2M que agent-runtime exige como X-API-Key en
    # /orchestrator/chat y /workflows/* (AGENT_RUNTIME_API_KEY del
    # lado runtime — compartida por todos los consumidores).
    agent_runtime_api_key: str = ""
    # "chat" = solo ephemeral /orchestrator/chat (T103) ·
    # "workflow" = solo durable /workflows/run (T104) ·
    # "auto" = workflow cuando hay intención/pendiente, chat si no.
    agent_runtime_mode: str = "chat"

    # auth-sdk / identity (staff SSO, product_slug=amasuia)
    identity_service_url: str = "http://localhost:8001"
    identity_jwks_url: str = "http://localhost:8001/.well-known/jwks.json"
    identity_issuer: str = "tectopia-identity-service"
    # Si está seteado, los JWT se verifican con HS256 + este secreto
    # (identity-service real firma HS256; el JWKS/RS256 queda como fallback).
    identity_jwt_secret: str = ""
    # Admin key M2M de identity-service (misma ADMIN_API_KEY de sus
    # /admin/*): autoriza POST /api/v1/products/grant para el
    # grant-on-login del producto amasuia. Vacío = grant deshabilitado.
    identity_admin_api_key: str = ""
    # Gate de producto en require_user (ciudadanos): exige
    # products:["amasuia"] o rol staff en el JWT. Rollout: NO activar
    # hasta que el grant-on-login haya cubierto a los usuarios
    # existentes (tokens viejos sin el claim quedarían en 403).
    require_product_claim: bool = False

    # CORS público (amasuia-web / app)
    cors_origins: str = "http://localhost:5173"

    # Admin/staff (ops, backoffice)
    admin_api_key: str = ""

    # Ingest edge: X-Ingest-Key global para POST /vigilancia/ingest/*
    ingest_api_key: str = ""

    # Modelos ML (T61/T64): manifiesto models.yaml firmado Ed25519 —
    # vive en el storage de evidencia bajo models/ (prod) o en un
    # archivo local (dev/tests vía models_manifest_path).
    models_pubkey: str = ""  # ed25519 verify key hex; vacío = dev sin firma
    models_dir: str = "/tmp/amasuia-models"  # caché local del worker
    models_manifest_key: str = "models/models.yaml"
    models_manifest_path: str = ""  # override de archivo local
    # Job `detect` del worker: nombre del modelo en el manifiesto.
    # Vacío = deshabilitado (el ingest no encola detecciones).
    detect_model: str = ""
    detect_confidence: float = 0.25

    # T24: residual mensual por cuenta activa instalada (centavos).
    # COMERCIAL.md: S/3-5/cam/mes → default S/4 = 400 centavos.
    installer_commission_cents: int = 400

    # Evidencia: disco local en dev, S3-compatible en prod
    evidence_storage_dir: str = "/tmp/amasuia-evidence"
    s3_endpoint_url: str = ""
    s3_bucket: str = "amasuia-evidence"
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_region: str = "us-east-1"

    # Entrega de evidencia (T35/T38): TTL de enlaces firmados y
    # marca de agua del PDF de denuncia (T36)
    evidence_url_ttl_s: int = 900
    evidence_pdf_watermark: str = "AMASUIA — EVIDENCIA VERIFICABLE"
    # Clave Ed25519 (priv, 32B hex) para firmar los anclas de cadena
    # que el worker publica por sitio. Vacío = anclaje deshabilitado
    # (dev). La pubkey se expone en /evidence/anchor-pubkey/.
    anchor_privkey: str = ""
    # Publicación externa del ancla: copia del JSON firmado a
    # s3://bucket/public/anchors/ (prefijo de lectura pública) y/o POST
    # a un webhook ajeno al operador. Un ancla que solo vive en la DB
    # del operador no prueba nada contra el propio operador.
    anchor_publish_s3: bool = True
    anchor_publish_url: str = ""

    # Geocerca del despliegue (Perú por defecto). Un despliegue en otra
    # jurisdicción la ajusta por env — antes estaba cableada en schemas
    # y queries, lo que hacía el código no-portable para terceros.
    geo_min_lat: float = -18.4
    geo_max_lat: float = 0.1
    geo_min_lon: float = -81.4
    geo_max_lon: float = -68.6

    # Operación: hora del digest diario (UTC) y umbrales por severidad.
    # CSV "sev:valor" — una política municipal distinta es env, no fork.
    digest_hour_utc: int = 13
    sla_minutes: str = "critical:15,high:60,med:240,low:1440"
    autoclose_idle_h: str = "low:2,med:6,high:24,critical:72"

    # Tracking federado por atributos (T20): matcher clase+zona+dir.
    # tracking_lost_ttl_s: sin punto nuevo en N s la sesión pasa a
    # 'lost' y el incidente vuelve a 'open'. match_min/max: umbrales
    # de score — ≥max agrega TrackPoint, entre ambos queda candidato.
    tracking_lost_ttl_s: int = 300
    tracking_match_min: float = 0.35
    tracking_match_max: float = 0.6
    # Velocidad mínima asumida (a pie) y margen geográfico del radio
    # alcanzable; horizonte del handoff sugerido.
    tracking_min_speed_mps: float = 2.0
    tracking_margin_m: float = 200.0
    tracking_suggest_horizon_s: int = 90
    tracking_suggest_max: int = 8

    # URL pública de la API — para enlaces absolutos compartibles (T47)
    public_api_url: str = "http://localhost:8110"

    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @staticmethod
    def _sev_map(csv: str) -> dict[str, float]:
        out: dict[str, float] = {}
        for part in csv.split(","):
            if ":" in part:
                k, _, v = part.partition(":")
                out[k.strip()] = float(v)
        return out

    def sla_minutes_map(self) -> dict[str, int]:
        return {k: int(v) for k, v in self._sev_map(self.sla_minutes).items()}

    def autoclose_idle_map(self) -> dict[str, float]:
        return self._sev_map(self.autoclose_idle_h)

    def validate_production(self) -> None:
        """Fail-fast en staging/production con defaults dev inseguros."""
        if self.app_env.lower() not in ("staging", "production"):
            return
        errors = []
        if "localhost" in self.database_url or "amasuia:amasuia@" in self.database_url:
            errors.append("DATABASE_URL apunta a default dev")
        if self.comms_gateway_api_key.startswith("dev-"):
            errors.append("COMMS_GATEWAY_API_KEY es un default dev")
        if not self.admin_api_key or self.admin_api_key.startswith("dev-"):
            errors.append("ADMIN_API_KEY faltante o default dev")
        if not self.ingest_api_key or self.ingest_api_key.startswith("dev-"):
            errors.append("INGEST_API_KEY faltante o default dev")
        if not self.comms_inbound_token:
            errors.append("COMMS_INBOUND_TOKEN faltante — inbound WhatsApp abierto")
        if self.agent_runtime_url and not self.agent_service_token:
            errors.append("AGENT_RUNTIME_URL sin AGENT_SERVICE_TOKEN")
        if self.agent_runtime_url and not self.agent_runtime_api_key:
            errors.append("AGENT_RUNTIME_URL sin AGENT_RUNTIME_API_KEY")
        if self.reniec_gateway_url and not self.reniec_gateway_api_key:
            errors.append("RENIEC_GATEWAY_URL sin RENIEC_GATEWAY_API_KEY")
        if "*" in self.cors_origin_list():
            errors.append("CORS_ORIGINS con '*' no permitido")
        if not self.models_pubkey:
            errors.append(
                "MODELS_PUBKEY faltante — manifiestos OTA/modelos sin "
                "verificación Ed25519 server-side"
            )
        if errors:
            raise ValueError(
                f"Config insegura para {self.app_env}: " + "; ".join(errors)
            )


settings = Settings()
