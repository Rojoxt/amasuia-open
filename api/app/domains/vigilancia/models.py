"""Modelos del dominio vigilancia (specs/amasuia-platform/data-model.md).

Nota: las credenciales de cámara NUNCA viven aquí (R11) — están en el edge.
"""

from datetime import datetime

from geoalchemy2 import Geometry
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db_base import Base


class PublicRegistration(Base):
    """Configuración única del registro público por correo."""

    __tablename__ = "public_registration"
    __table_args__ = (CheckConstraint("id = 1", name="single_registration_policy"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)


class Site(Base):
    """Predio protegido (hogar/negocio/municipio)."""

    __tablename__ = "sites"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    owner_user_id: Mapped[str | None] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    type: Mapped[str] = mapped_column(
        String(20), default="home"
    )  # home|business|municipal
    geom = mapped_column(Geometry("POINT", srid=4326), nullable=True)
    district_code: Mapped[str | None] = mapped_column(String(6), index=True)
    municipal_opt_in: Mapped[bool] = mapped_column(Boolean, default=False)
    # N6 doble opt-in: timestamp = prueba de consentimiento explícito del
    # propietario para federación municipal (no basta el flag por defecto).
    municipal_opt_in_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    contact_phone: Mapped[str | None] = mapped_column(String(20))  # WhatsApp owner
    # T34: pubkey X25519 del ciudadano (hex) — el edge cifra snapshot/
    # clip con SealedBox para esta clave; la nube solo guarda
    # ciphertext. NULL = evidencia en claro (comportamiento actual).
    evidence_pubkey: Mapped[str | None] = mapped_column(String(64))
    signed_e2e_policy: Mapped[dict | None] = mapped_column(JSONB)
    # Plan de producto → retención de evidencia (ver PLAN_RETENTION_DAYS
    # en worker): free 7d, vecino 30d (default), pro 90d, municipal 365d.
    plan: Mapped[str] = mapped_column(
        String(20), default="vecino", server_default="vecino"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Agent(Base):
    """Edge device (box) o agente embebido (dhop/heop)."""

    __tablename__ = "agents"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id"), index=True)
    kind: Mapped[str] = mapped_column(String(10), default="box")  # box|dhop|heop
    model: Mapped[str | None] = mapped_column(String(80))
    serial: Mapped[str | None] = mapped_column(String(80))
    firmware_ver: Mapped[str | None] = mapped_column(String(40))
    device_key_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    # Rotación con gracia (M-fix): el pairing deposita aquí la nueva key;
    # la activa sigue válida hasta el primer uso exitoso de la nueva —
    # generar el código sin completar el pareo ya no desconecta al edge.
    pending_device_key_hash: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )
    # Key activa anterior, retirada en la última rotación completada.
    # Sirve para DETECTAR el 401-loop: un edge con pairing obsoleto
    # presenta exactamente esta key — el watchdog distingue "desvinculado,
    # re-parear" de "sin energía/internet" (observado en prod: 342×401
    # en 3h reportados como 'sin heartbeat').
    retired_device_key_hash: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )
    # Última vez que este edge presentó su key retirada (auth fallida).
    # Se limpia sola: un heartbeat exitoso posterior actualiza
    # last_seen_at y la condición deja de cumplirse.
    stale_key_seen_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(20), default="provisioning"
    )  # provisioning|online|offline|degraded
    caps: Mapped[dict | None] = mapped_column(JSONB)
    # Pubkey Ed25519 del edge — PINNEADA en el primer heartbeat que la
    # anuncia; después es inmutable (rotar requiere acción admin +
    # audit, si no cualquiera con la device_key podría re-firmar el
    # pasado). `caps.evidence_pubkey` queda como valor reportado, no
    # como fuente de verdad para la verificación.
    evidence_pubkey: Mapped[str | None] = mapped_column(String(64))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decommissioned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class E2EDevice(Base):
    """Dispositivo (navegador/equipo) con llave E2E propia.

    Spec E2E-MULTIDISPOSITIVO: el servidor almacena únicamente pubkeys
    X25519 y metadatos — el zero-access no cambia, la llave privada
    jamás sale del equipo. El primer dispositivo del usuario nace
    active por sesión (bootstrap, mismo nivel de confianza que el
    flujo evidence_pubkey vigente); los siguientes requieren endoso
    ECDH de un dispositivo activo — la sesión sola no basta para
    registrar llaves nuevas (invariante zero-access)."""

    __tablename__ = "e2e_devices"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)  # uuid cliente
    owner_user_id: Mapped[str] = mapped_column(String(128), index=True)
    pubkey: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(120), default="")
    # pending_endorsement|active|revoked
    status: Mapped[str] = mapped_column(String(20), default="pending_endorsement")
    nonce: Mapped[str | None] = mapped_column(String(64))
    # Challenge ECDH de endoso en curso (server_eph_priv hex, endorser_id,
    # expira) — efímero; se limpia al completar o expirar.
    endorsement_challenge: Mapped[dict | None] = mapped_column(JSONB)
    endorsed_by: Mapped[str | None] = mapped_column(String(36))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class AgentNetSample(Base):
    """Muestra de contadores WAN del edge (una por heartbeat).

    counters: {op: bytes_acumulados_desde_arranque} — ops: events,
    clips, retro_results, live_frame, ota, heartbeat, other. El tráfico
    LAN a cámaras no cuenta: solo lo que sale del choke point de uplink
    hacia la nube."""

    __tablename__ = "agent_net_samples"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    agent_id: Mapped[int] = mapped_column(ForeignKey("agents.id"), index=True)
    counters: Mapped[dict] = mapped_column(JSONB)
    ts: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class Camera(Base):
    """Cámara registrada. stream_* guarda paths, no credenciales."""

    __tablename__ = "cameras"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id"), index=True)
    agent_id: Mapped[int | None] = mapped_column(
        ForeignKey("agents.id"), index=True, nullable=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    brand: Mapped[str | None] = mapped_column(String(60))
    model: Mapped[str | None] = mapped_column(String(80))
    onvif_profile: Mapped[str | None] = mapped_column(String(20))
    stream_main: Mapped[str | None] = mapped_column(Text)
    stream_sub: Mapped[str | None] = mapped_column(Text)
    has_audio: Mapped[bool] = mapped_column(Boolean, default=False)
    has_analytics: Mapped[bool] = mapped_column(Boolean, default=False)
    caps: Mapped[dict | None] = mapped_column(JSONB)
    zone_hint: Mapped[str | None] = mapped_column(String(120))
    push_token_hash: Mapped[str | None] = mapped_column(String(64))
    # Opt-in del propietario (R37): webcam comunitaria servida por el
    # proxy público. Sin este flag el sistema permanece zero-access.
    is_public: Mapped[bool] = mapped_column(Boolean, default=False)
    # R41: la cámara acepta solicitudes de evidencia on-demand de
    # reportes vecinos cercanos (evidence_requests). Desde el issue
    # #206 nace ACTIVA por defecto — el owner la apaga por cámara o
    # masivamente desde Configuración; apagado = jamás recibe ni
    # responde solicitudes.
    assist_reports: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true"
    )
    geom = mapped_column(Geometry("POINT", srid=4326), nullable=True)
    # Geo-IA spec B1: orientación de la cámara para handoff FOV-aware.
    # azimuth_deg 0-359 (0=N, 90=E); coverage_m = alcance efectivo del
    # lente; fov_deg = apertura del cono de visión. Nullables con
    # defaults: cámaras sin captura siguen en el matcher legacy.
    azimuth_deg: Mapped[float | None] = mapped_column(nullable=True)
    fov_deg: Mapped[float | None] = mapped_column(nullable=True)
    coverage_m: Mapped[float | None] = mapped_column(nullable=True)
    altitude_m: Mapped[float | None] = mapped_column(nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), default="active"
    )  # active|inactive|offline|following
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class CameraRule(Base):
    __tablename__ = "camera_rules"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id"), index=True)
    kind: Mapped[str] = mapped_column(
        String(20)
    )  # zone|line_cross|dwell|schedule|audio|classes
    config: Mapped[dict] = mapped_column(JSONB)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class Event(Base):
    """Disparo crudo del edge, ya verificado por IA local."""

    __tablename__ = "events"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id"), index=True)
    agent_id: Mapped[int | None] = mapped_column(ForeignKey("agents.id"), nullable=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id"), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    source: Mapped[str] = mapped_column(
        String(20)
    )  # motion|ivs|isapi|pullpoint|audio|audio_fused|poll|push
    objects: Mapped[list | None] = mapped_column(JSONB)  # [{class,score,bbox}]
    audio_hits: Mapped[dict | None] = mapped_column(JSONB)  # [{class,score}]
    snapshot_key: Mapped[str | None] = mapped_column(String(300))
    clip_key: Mapped[str | None] = mapped_column(String(300), nullable=True)
    # Retención por plan: timestamp en que se borraron los binarios
    # (snapshot/clip/derivados). La fila y el chain_hash permanecen —
    # la prueba de existencia no se destruye con el purgado.
    media_purged_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Consistencia DB↔storage (T63): el sweep marca cuándo detectó que
    # una key referenciada no existe en ningún backend — distinto de
    # `media_purged_at` (borrado intencional por retención). None = OK
    # o no verificado. Se limpia solo si el objeto reaparece.
    media_missing_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # T65: pHash perceptual (64-bit hex) — misma escena → mismo hash
    snapshot_phash: Mapped[str | None] = mapped_column(String(16), index=True)
    # T79: apariencia por detección [{class,color}] — color dominante
    # del bbox del objeto (señal débil de match para tracking, no
    # biometría). Computado server-side al ingerir el snapshot.
    appearance: Mapped[list | None] = mapped_column(JSONB)
    signature_sha256: Mapped[str | None] = mapped_column(String(64))
    # T33 ledger: firma Ed25519 del edge + hash-chain por sitio
    signature_ed25519: Mapped[str | None] = mapped_column(String(128))
    # Resultado de la verificación al ingerir (None = sin firma o sin
    # pubkey pinneada todavía). Se computa una vez — verificar lazy en
    # cada /evidence/verify/ ocultaba firmas inválidas durante meses.
    signature_valid: Mapped[bool | None] = mapped_column(Boolean)
    snapshot_sha256: Mapped[str | None] = mapped_column(String(64))
    chain_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    prev_chain_hash: Mapped[str | None] = mapped_column(String(64))
    # T34 E2E: el binario almacenado es ciphertext cuando el sitio
    # tiene evidence_pubkey. wrapped_keys = {etiqueta: hex} — la
    # content-key XSalsa20 envuelta por SealedBox por destinatario
    # ("citizen" del propietario; grants agregan más).
    enc_scheme: Mapped[str | None] = mapped_column(String(32))
    wrapped_keys: Mapped[dict | None] = mapped_column(JSONB)
    severity_tentative: Mapped[str] = mapped_column(String(10), default="low")
    status: Mapped[str] = mapped_column(
        String(15), default="new", index=True
    )  # new|verifying|confirmed|discarded|correlated
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Incident(Base):
    __tablename__ = "incidents"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id"), index=True)
    reporter_sub: Mapped[str | None] = mapped_column(String(128), index=True)
    geom = mapped_column(Geometry("POINT", srid=4326), nullable=True)
    opened_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    kind: Mapped[str] = mapped_column(
        String(30)
    )  # intrusion|loitering|gunshot|vehicle_zone|tamper|audio_alert
    severity: Mapped[str] = mapped_column(
        String(10), default="med"
    )  # low|med|high|critical
    status: Mapped[str] = mapped_column(
        String(15), default="open", index=True
    )  # open|tracking|resolved|false_positive
    first_event_id: Mapped[int | None] = mapped_column(ForeignKey("events.id"))
    verified_by: Mapped[str | None] = mapped_column(String(64))
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    resolution_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # Operación municipal a escala: distrito congelado al abrirse
    # (filtrar/agrupar sin join), prioridad compuesta (cola "qué
    # atender primero"), asignación a operador y SLA por severidad.
    district_code: Mapped[str | None] = mapped_column(String(6), index=True)
    # Grupo federado cross-sitio (piloto urbanización): incidentes de
    # casas vecinas opted-in que probablemente son el mismo hecho
    # físico. NO fusiona custodia — cada incidente sigue siendo de su
    # sitio; el grupo solo permite vistas agregadas municipales.
    federated_group: Mapped[str | None] = mapped_column(String(40), index=True)
    priority_score: Mapped[float | None] = mapped_column(Float, index=True)
    assigned_to: Mapped[str | None] = mapped_column(String(64), index=True)
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sla_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class IncidentEvent(Base):
    __tablename__ = "incident_events"

    incident_id: Mapped[int] = mapped_column(
        ForeignKey("incidents.id"), primary_key=True
    )
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), primary_key=True)
    # Feedback del operador: el incidente se resolvió como falso
    # positivo → el evento queda etiquetado para el dataset de
    # evaluación (T66) y para la tasa FP por cámara.
    is_fp: Mapped[bool] = mapped_column(Boolean, server_default="false")
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class IncidentStatHourly(Base):
    """Agregado materializado (hora, distrito, kind) — el worker lo
    recalcula por upsert; alimenta heatmap/tendencias sin escanear
    la tabla viva de incidents."""

    __tablename__ = "incident_stats_hourly"
    __table_args__ = (
        UniqueConstraint(
            "bucket_hour",
            "district_code",
            "kind",
            name="uq_ish",
            postgresql_nulls_not_distinct=True,
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    bucket_hour: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    district_code: Mapped[str | None] = mapped_column(String(6))
    kind: Mapped[str] = mapped_column(String(30))
    count: Mapped[int] = mapped_column(Integer, server_default="0")


class TrackingSession(Base):
    __tablename__ = "tracking_sessions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id"), index=True)
    subject_attrs: Mapped[dict | None] = mapped_column(JSONB)  # {class,color,direction}
    status: Mapped[str] = mapped_column(
        String(15), default="active"
    )  # active|lost|resolved
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Estado derivado del último punto confirmado — el matcher lo usa
    # para la zona alcanzable y la UI para pintar "última posición".
    last_cam_id: Mapped[int | None] = mapped_column(
        ForeignKey("cameras.id"), nullable=True
    )
    last_point_ts: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_geom = mapped_column(Geometry("POINT", srid=4326), nullable=True)
    # Velocidad EMA (m/s) y modo inferido: calibran el radio de
    # búsqueda — a pie el cerco es chico, en auto cubre la avenida.
    speed_mps: Mapped[float | None] = mapped_column(Float)
    mode: Mapped[str | None] = mapped_column(String(10))  # foot|moto|auto
    # Handoff federado: próximas cámaras opt-in del corredor probable
    # (las sugiere el matcher tras cada punto; la UI las resalta).
    suggested_cams: Mapped[list | None] = mapped_column(JSONB)


class TrackPoint(Base):
    __tablename__ = "track_points"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("tracking_sessions.id"), index=True
    )
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id"))
    # Evento que originó el punto — la ruta queda enlazada al ledger:
    # cada avistamiento es evidencia verificable, no una anotación.
    event_id: Mapped[int | None] = mapped_column(
        ForeignKey("events.id"), nullable=True, index=True
    )
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    geom = mapped_column(Geometry("POINT", srid=4326), nullable=True)
    confidence: Mapped[int | None] = mapped_column(Integer)
    # True = agregado por el matcher; False = anotado por el operador.
    auto: Mapped[bool] = mapped_column(Boolean, default=True)


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    incident_id: Mapped[int | None] = mapped_column(
        ForeignKey("incidents.id"), index=True, nullable=True
    )
    channel: Mapped[str] = mapped_column(String(15))  # whatsapp|sms|push|email
    recipient: Mapped[str] = mapped_column(String(120))
    payload: Mapped[dict | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(
        String(15), default="queued"
    )  # queued|sent|delivered|acked|failed
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class VerifyQueue(Base):
    __tablename__ = "verify_queue"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), index=True)
    priority: Mapped[int] = mapped_column(Integer, default=50)
    assigned_to: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(
        String(15), default="pending"
    )  # pending|confirmed|rejected
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Authority(Base):
    __tablename__ = "authorities"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    kind: Mapped[str] = mapped_column(
        String(30)
    )  # pnp_comisaria|serenazgo|seguridad_ciudadana
    name: Mapped[str] = mapped_column(String(200))
    geom = mapped_column(Geometry("POINT", srid=4326), nullable=True)
    coverage = mapped_column(Geometry("POLYGON", srid=4326), nullable=True)
    contact_channels: Mapped[dict | None] = mapped_column(JSONB)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class MunicipalAgreement(Base):
    __tablename__ = "municipal_agreements"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    district_code: Mapped[str] = mapped_column(String(6), index=True)
    municipality_name: Mapped[str] = mapped_column(String(200))
    scope: Mapped[dict | None] = mapped_column(
        JSONB
    )  # {feeds:[eventos_federados,stats]}
    status: Mapped[str] = mapped_column(
        String(20), default="draft"
    )  # draft|active|suspended
    legal_basis: Mapped[str | None] = mapped_column(
        String(60)
    )  # ley30120|ord2156|convenio
    signed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class StaffDistrict(Base):
    """Jurisdicción de un usuario de autoridad (police/serenazgo).

    Identity-service no emite claims `districts` — es genérico multi-
    producto. La jurisdicción es dominio AmasuIA: se asigna aquí por
    un admin de plataforma y se une con los distritos del JWT (si los
    hubiera). Sin fila → el scope queda vacío y no ve nada (fail
    closed, igual que antes).
    """

    __tablename__ = "staff_districts"
    __table_args__ = (
        UniqueConstraint("user_sub", "district_code", name="uq_staff_district"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_sub: Mapped[str] = mapped_column(String(64), index=True)
    district_code: Mapped[str] = mapped_column(String(6), index=True)
    granted_by: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class AuditLog(Base):
    """Accesos a evidencia, live-view, exportaciones — inmutable."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    actor_user_id: Mapped[str] = mapped_column(String(64), index=True)
    action: Mapped[str] = mapped_column(
        String(30)
    )  # view_evidence|live_view|export|config_change
    resource: Mapped[str] = mapped_column(String(40))
    resource_id: Mapped[str | None] = mapped_column(String(80))
    ip: Mapped[str | None] = mapped_column(String(45))
    detail: Mapped[dict | None] = mapped_column(JSONB)
    ts: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ContactRequest(Base):
    """Lead del formulario de contacto de la landing (sin auth, rate-limit)."""

    __tablename__ = "contact_requests"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(200))
    telefono: Mapped[str | None] = mapped_column(String(30))
    organizacion: Mapped[str | None] = mapped_column(String(200))
    mensaje: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        String(15), default="new"
    )  # new|contacted|discarded
    # dueño del ticket cuando viene del portal autenticado (null = lead público)
    user_sub: Mapped[str | None] = mapped_column(String(64), index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class EvidenceDelivery(Base):
    """Entrega controlada de evidencia (T35/T38).

    Cada fila representa un enlace firmado a un binario de evidencia
    (snapshot, clip o PDF de denuncia). El token solo se guarda hasheado
    — quien tenga la URL puede descargar, y cada descarga queda contada
    y auditada (N7). `revoked_at` permite invalidar antes del TTL.
    """

    __tablename__ = "evidence_deliveries"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    incident_id: Mapped[int | None] = mapped_column(
        ForeignKey("incidents.id"), index=True
    )
    event_id: Mapped[int | None] = mapped_column(ForeignKey("events.id"))
    kind: Mapped[str] = mapped_column(String(15))  # snapshot|clip|complaint_pdf|live
    storage_key: Mapped[str] = mapped_column(String(300))
    media_type: Mapped[str] = mapped_column(String(60))
    folio: Mapped[str | None] = mapped_column(String(64))  # sha256 del PDF
    issued_by: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    downloads: Mapped[int] = mapped_column(Integer, default=0)
    first_download_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_download_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class AccessGrant(Base):
    """Acceso E2E a un evento cifrado (T34).

    El ciudadano desenvuelve la content-key del evento con su
    privkey (client-side) y la re-envuelve con la pubkey del grantee
    (oficial/operador). La API solo guarda el blob envuelto — nunca
    la content-key en claro, por eso la nube opera sobre ciphertext.
    """

    __tablename__ = "access_grants"
    __table_args__ = (
        UniqueConstraint("event_id", "grantee_sub", name="uq_grant_event_grantee"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id"), index=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), index=True)
    grantee_sub: Mapped[str] = mapped_column(String(128), index=True)
    wrapped_key: Mapped[str] = mapped_column(Text)
    created_by: Mapped[str] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DeviceToken(Base):
    """Token FCM/push del dispositivo móvil del ciudadano (R23 push).

    `disabled_at` se setea cuando Expo reporta DeviceNotRegistered
    (app desinstalada) — el dispatch salta esos tokens; `last_seen_at`
    marca el último re-registro desde la app."""

    __tablename__ = "device_tokens"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    token: Mapped[str] = mapped_column(String(300), unique=True)
    platform: Mapped[str] = mapped_column(
        String(15), default="android"
    )  # android|ios|web
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    disabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MediaJob(Base):
    """Job de procesamiento de media (T60): clip → status → result.

    Idempotente por (event_id, kind, model_version) — el enqueue hace
    INSERT ... ON CONFLICT DO NOTHING. La cola vive en Redis Streams
    (`amasuia:mediaq`); esta tabla es la fuente de verdad del estado.
    """

    __tablename__ = "media_jobs"
    __table_args__ = (
        UniqueConstraint("event_id", "kind", "model_version", name="uq_media_job"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), index=True)
    kind: Mapped[str] = mapped_column(
        String(20), default="probe"
    )  # probe|transcode|detect
    model_version: Mapped[str] = mapped_column(String(40), default="-")
    status: Mapped[str] = mapped_column(
        String(12), default="queued", index=True
    )  # queued|running|done|failed
    result: Mapped[dict | None] = mapped_column(JSONB)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(String(500))
    queued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Detection(Base):
    """Detección normalizada (T61): 2ª pasada del worker sobre el
    snapshot del evento. Una fila por objeto; bbox normalizado
    [x1,y1,x2,y2] ∈ 0..1 respecto a la imagen original — independiente
    de la resolución y del letterbox del modelo."""

    __tablename__ = "detections"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), index=True)
    model_version: Mapped[str] = mapped_column(String(60))
    cls: Mapped[str] = mapped_column(String(40), index=True)
    score: Mapped[float] = mapped_column(Float)
    bbox: Mapped[list] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ChainAnchor(Base):
    """Anclaje periódico del chain head por sitio (R31 endurecido).

    El worker firma (site_id|head_event_id|chain_head|events_count|ts)
    con la clave de anclaje del servidor. El ciudadano puede exportar
    el ancla: un ancla publicada fuera del sistema (digest WhatsApp,
    TSA futura) prueba que ese estado de la cadena existía en ese
    instante — la operador no puede reescribir la historia anterior
    sin invalidar el ancla que el ciudadano conserva.
    """

    __tablename__ = "chain_anchors"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id"), index=True)
    head_event_id: Mapped[int] = mapped_column(BigInteger)
    chain_head: Mapped[str] = mapped_column(String(64))
    events_count: Mapped[int] = mapped_column(Integer)
    anchored_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    signature: Mapped[str] = mapped_column(String(128))


class UserProfile(Base):
    """Datos de perfil editables a nivel de aplicación (T-ux).

    Identity-service es la fuente de verdad de email/contraseña; aquí
    vive lo que el usuario puede cambiar sin tocar identidad: nombre
    visible y teléfono de contacto. Compartido por vecino y autoridad.
    """

    __tablename__ = "user_profiles"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    sub: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    # El JWT de identity no siempre trae claim `email` — se captura en
    # login (la API ve el email en claro) como fallback de solo lectura.
    email: Mapped[str | None] = mapped_column(String(254))
    display_name: Mapped[str | None] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(30))
    # T34: pubkey X25519 del usuario — la autoridad publica la suya
    # para recibir access_grants (content-keys re-envueltas).
    pubkey: Mapped[str | None] = mapped_column(String(64))
    # T99/R42: teléfono verificado por OTP (vía comms-gateway) — habilita
    # reportes WhatsApp con identidad, is_public y grants de evidencia.
    phone_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reports_suspended_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Suspensión local (T99/R43): identity-service sigue siendo dueño de
    # sesiones/password; aquí el operador plataforma suspende la cuenta
    # en el dominio (endpoints sensibles fail-closed).
    status: Mapped[str] = mapped_column(
        String(16), default="active", server_default="active", index=True
    )  # active|suspended
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ExternalInbound(Base):
    """Mensaje entrante de un canal externo (T92/T96): WhatsApp/SMS/voz
    vía comms-gateway → evidencia o denuncia a un caso.

    La fila se guarda SIEMPRE (auditoría del canal), aunque el
    remitente no matchee ningún sitio — el `status` dice qué se hizo
    con él. `event_id` del gateway es UNIQUE → idempotencia ante
    retries del dispatcher.
    """

    __tablename__ = "external_inbounds"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    # Idempotencia: el gateway reintenta ante timeouts — el mismo
    # event_id no debe crear dos incidentes.
    event_id: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    channel: Mapped[str] = mapped_column(String(16))  # whatsapp|sms|voice
    provider: Mapped[str] = mapped_column(String(24))  # meta_cloud|twilio|…
    profile_key: Mapped[str] = mapped_column(String(64))
    sender_phone: Mapped[str] = mapped_column(String(30), index=True)
    sender_name: Mapped[str | None] = mapped_column(String(200))
    # text|image|video|document|location (ContentType del gateway)
    content_type: Mapped[str] = mapped_column(String(16))
    text: Mapped[str | None] = mapped_column(Text)
    # Referencias de media — el binario se baja bajo demanda vía url
    # (claim-check del gateway), la fila guarda la ref para reintento.
    media_url: Mapped[str | None] = mapped_column(Text)
    media_mime: Mapped[str | None] = mapped_column(String(64))
    media_filename: Mapped[str | None] = mapped_column(String(255))
    # Resultado del matching — qué se hizo con el mensaje.
    user_id: Mapped[str | None] = mapped_column(String(128))
    site_id: Mapped[int | None] = mapped_column(ForeignKey("sites.id"))
    incident_id: Mapped[int | None] = mapped_column(ForeignKey("incidents.id"))
    event_db_id: Mapped[int | None] = mapped_column(ForeignKey("events.id"))
    status: Mapped[str] = mapped_column(
        String(16), default="received"
    )  # received|matched|attached|rejected|error
    detail: Mapped[dict | None] = mapped_column(JSONB)


class EvidenceRequest(Base):
    """Solicitud de evidencia on-demand (R41/T98): un reporte ciudadano
    con ubicación pide capturas a cámaras `assist_reports` cercanas.

    El reporte NO da acceso a la cámara — cada dueño consintió con su
    flag y la captura resultante entra a la cadena de custodia como
    evento normal (firmada/encadenada si el edge lo soporta).
    """

    __tablename__ = "evidence_requests"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    reporter_sub: Mapped[str] = mapped_column(String(128), index=True)
    reporter_phone: Mapped[str | None] = mapped_column(String(30))
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    radius_m: Mapped[int] = mapped_column(Integer, default=300)
    note: Mapped[str | None] = mapped_column(String(500))
    # Si el reporte nace de un incidente existente (p.ej. citizen_report
    # de WhatsApp), la evidencia se adjunta a ese caso.
    incident_id: Mapped[int | None] = mapped_column(
        ForeignKey("incidents.id"), index=True
    )
    status: Mapped[str] = mapped_column(
        String(16), default="pending", index=True
    )  # pending|fulfilled|partial|no_match|no_cameras|expired|denied
    fulfilled_count: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    # R51/R52 búsqueda histórica en la red vecinal (spec BUSQUEDA-HISTORICA-RED.md)
    search_mode: Mapped[str] = mapped_column(
        String(10), default="forward", server_default="forward"
    )  # forward|retro
    ts_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ts_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    class_hint: Mapped[str | None] = mapped_column(String(20))
    # R51: pubkey X25519 del reporter capturada al crear — el edge sella
    # los matches retro para ELLA (regla 13: la evidencia es del caso,
    # no del dueño de la cámara). NULL en forward o si el reporter no
    # tiene clave publicada (el edge debe fail-closed en retro).
    reporter_pubkey: Mapped[str | None] = mapped_column(String(64))


class EvidenceRequestTarget(Base):
    """Cámara invitada a responder una evidence_request."""

    __tablename__ = "evidence_request_targets"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    request_id: Mapped[int] = mapped_column(
        ForeignKey("evidence_requests.id"), index=True
    )
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id"), index=True)
    agent_id: Mapped[int | None] = mapped_column(ForeignKey("agents.id"))
    status: Mapped[str] = mapped_column(
        String(24), default="queued", index=True
    )  # queued|awaiting_consent|consented|searching|uploaded|no_match|denied|expired
    evidence_event_id: Mapped[int | None] = mapped_column(ForeignKey("events.id"))
    detail: Mapped[dict | None] = mapped_column(JSONB)
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    match_count: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class PendingClip(Base):
    """Clip subido antes de que su evento se flushee (edge envía el
    clip en cuanto lo captura; el evento puede tardar minutos en el
    buffer). Se enlaza en ingest por (camera_id, ts) y se borra."""

    __tablename__ = "pending_clips"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id"), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    clip_key: Mapped[str] = mapped_column(String(300))
    enc_scheme: Mapped[str | None] = mapped_column(String(20))


class UserVerification(Base):
    """Solicitud de verificación de usuario (T99/R42-R43).

    `kind`: phone (OTP, auto-aprueba al confirmar código) | document
    (revisión humana por plataforma). `payload` guarda metadatos
    (session_id OTP, doc kind/ref) — nunca archivos en claro;
    `document_key` es la ref cifrada en storage si hay adjunto.
    """

    __tablename__ = "user_verifications"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    user_sub: Mapped[str] = mapped_column(String(128), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # phone|document
    status: Mapped[str] = mapped_column(
        String(16), default="pending", index=True
    )  # pending|approved|rejected|expired
    payload: Mapped[dict | None] = mapped_column(JSONB)
    document_key: Mapped[str | None] = mapped_column(String(300))
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_by: Mapped[str | None] = mapped_column(String(128))
    review_note: Mapped[str | None] = mapped_column(String(500))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class InstallerProfile(Base):
    """Técnico/instalador certificado (T24).

    `sub` referencia al usuario (identity) que opera el portal.
    `service_geom` es el punto base del técnico; `service_radius_km`
    define el área que cubre para la escalación geográfica de T41.
    """

    __tablename__ = "installer_profiles"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    sub: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    business_name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(30))
    service_geom = mapped_column(Geometry("POINT", srid=4326), nullable=True)
    service_radius_km: Mapped[int] = mapped_column(Integer, default=15)
    status: Mapped[str] = mapped_column(
        String(16), default="active", server_default="active", index=True
    )  # active|suspended
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class InstallerSite(Base):
    """Vínculo instalador ↔ sitio (T24): qué técnico instaló la
    cuenta. Un sitio solo puede tener UN instalador titular — las
    comisiones no se reparten en v1."""

    __tablename__ = "installer_sites"
    __table_args__ = (UniqueConstraint("site_id", name="uq_installer_sites_site"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    installer_id: Mapped[int] = mapped_column(
        ForeignKey("installer_profiles.id"), index=True
    )
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class CommissionEntry(Base):
    """Ledger de comisiones residuales (T24): una fila por
    (instalador, sitio, período YYYY-MM). Se materializa de forma
    idempotente al consultar el estado de cuenta — el residual corre
    mientras el sitio siga activo (≥1 agente reportando)."""

    __tablename__ = "commission_entries"
    __table_args__ = (
        UniqueConstraint(
            "installer_id", "site_id", "period", name="uq_commission_period"
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    installer_id: Mapped[int] = mapped_column(
        ForeignKey("installer_profiles.id"), index=True
    )
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id"))
    period: Mapped[str] = mapped_column(String(7))  # YYYY-MM
    amount_cents: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(
        String(16), default="accrued", server_default="accrued"
    )  # accrued|paid
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ChatSession(Base):
    """Sesión del asistente unificado web (spec ASISTENTE-UNIFICADO).

    `owner_key` identifica al actor: `user:<sub>` si hay JWT o
    `dev:<device_id>` para anónimos del widget. `agent_target` es el
    último especialista activo (sticky routing)."""

    __tablename__ = "chat_sessions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_key: Mapped[str] = mapped_column(String(160), index=True)
    title: Mapped[str | None] = mapped_column(String(200))
    agent_target: Mapped[str | None] = mapped_column(String(64))
    runtime_session_id: Mapped[str | None] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ChatMessage(Base):
    """Mensaje de una sesión de chat. `role`: user|assistant|system.
    `agent_id` registra qué especialista respondió (None = router/direct).
    `attachments`/`meta` guardan refs de media/voz sin plaintext sensible."""

    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    session_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("chat_sessions.id"), index=True
    )
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)
    agent_id: Mapped[str | None] = mapped_column(String(64))
    reply_to_id: Mapped[int | None] = mapped_column(BigInteger)
    report_verification_id: Mapped[int | None] = mapped_column(
        ForeignKey("user_verifications.id", ondelete="SET NULL")
    )
    attachments: Mapped[list | None] = mapped_column(JSONB)
    meta: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class LegalDocument(Base):
    """Documento legal publicado (términos, privacidad, cookies, aviso legal).

    La plataforma sube un .pdf/.docx/.txt desde la consola admin; el
    API extrae el texto (`content_text`) para render nativo en la web
    y conserva el archivo original en storage (`storage_key`) para
    descarga. Solo una versión `is_active` por `kind` — el índice
    parcial lo garantiza; el historial queda para trazabilidad.
    """

    __tablename__ = "legal_documents"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    kind: Mapped[str] = mapped_column(String(40), index=True)  # ver LEGAL_KINDS
    title: Mapped[str] = mapped_column(String(200))
    filename: Mapped[str] = mapped_column(String(300))
    content_type: Mapped[str] = mapped_column(String(100))
    storage_key: Mapped[str] = mapped_column(String(300))
    content_text: Mapped[str] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    uploaded_by: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class DownloadFlag(Base):
    """Visibilidad de binarios en /descargar (piloto).

    Una fila por artefacto (`edge_pc`, `apk`); sin fila = visible
    (comportamiento histórico). La plataforma los apaga/enciende
    desde la consola admin sin tocar la web.
    """

    __tablename__ = "download_flags"

    kind: Mapped[str] = mapped_column(String(40), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_by: Mapped[str | None] = mapped_column(String(64))
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), onupdate=func.now()
    )
