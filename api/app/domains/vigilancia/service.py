"""Lógica de dominio: evento → incidente, severidad, despacho de alertas.

R21/R22 del spec: correlación espacio-temporal de eventos para formar
incidents y tracking_sessions (por atributos, sin biometría).
"""

import logging
from datetime import UTC, datetime, timedelta

from geoalchemy2 import Geography
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.comms_client import CommsClient
from app.core.push_client import send_push
from app.domains.vigilancia.models import (
    Alert,
    Camera,
    DeviceToken,
    Event,
    Incident,
    IncidentEvent,
    Site,
    UserProfile,
    VerifyQueue,
)

log = logging.getLogger(__name__)

# Ventana de correlación: eventos del mismo site dentro de N minutos se
# agrupan al incident abierto existente (en vez de abrir uno por evento).
CORRELATION_WINDOW_MIN = 5

# Episodio de flap de señal: una cámara inestable (caída → restored →
# caída…) no debe abrir un incidente nuevo por cada caída. Si el último
# camera_signal_lost de ESTA cámara se resolvió dentro de la ventana,
# el evento reabre ese mismo incidente en vez de crear otro — el piloto
# Jimmy generó 6 incidents idénticos en 75 min por esto.
SIGNAL_FLAP_WINDOW = timedelta(hours=2)

# T65 — dedup por escena: si el snapshot es perceptualmente idéntico a
# uno reciente de la MISMA cámara, el evento no abre incidente nuevo
# (bandera/luz/compresión repiten la escena sin novedad real).
SCENE_DEDUP_WINDOW_H = 6
SCENE_DEDUP_MAX_HAMMING = 6

# Prioridad compuesta del incidente (cola "qué atender primero"):
# peso de severidad × multiplicador de kind × factor de confianza.
_SEV_WEIGHT = {"low": 0.25, "med": 0.5, "high": 0.75, "critical": 1.0}
_KIND_MULT = {
    "gunshot": 1.5,
    "armed_intrusion": 1.4,
    "intrusion": 1.2,
    "tamper": 1.1,
    "camera_signal_lost": 0.7,
    "citizen_report": 0.8,
}

# SLA de atención por severidad — la métrica que un municipio mide.
# Configurable por despliegue vía SLA_MINUTES (env); el default es el
# del producto: critical 15m / high 1h / med 4h / low 24h.
SLA_MINUTES = {"critical": 15, "high": 60, "med": 240, "low": 1440}

# Federated grouping (piloto urbanización): incidentes de casas
# vecinas opted-in que probablemente son el mismo hecho físico se
# marcan con el mismo `federated_group` — la vista municipal puede
# mostrarlos como UN evento correlacionado sin fusionar custodia
# (cada incidente sigue siendo de su sitio y de su dueño).
# Solo sitios con municipal_opt_in participan: el que no consintió
# no aparece en el cluster municipal ni dispara agrupación.
_FED_FAMILY = {
    "intrusion": "person",
    "armed_intrusion": "person",
    "vehicle_zone": "vehicle",
    "gunshot": "audio",
    "audio_alert": "audio",
    "tamper": "tamper",
}
FEDERATED_RADIUS_M = 500


def _fed_family(kind: str) -> str | None:
    return _FED_FAMILY.get(kind)


def compute_priority(severity: str, kind: str, confidence: float) -> float:
    """0..~1.5 — combina qué tan grave es, qué tipo de amenaza y
    cuánto confía la detección. confidence 0..1 (0.5 si no hay)."""
    sev = _SEV_WEIGHT.get(severity, 0.5)
    mult = _KIND_MULT.get(kind, 1.0)
    conf = 0.5 + 0.5 * min(max(confidence or 0.5, 0.0), 1.0)
    return round(sev * mult * conf, 3)


def sla_due(severity: str, opened: datetime) -> datetime:
    from app.config import settings

    minutes = settings.sla_minutes_map().get(severity, 1440)
    return opened + timedelta(minutes=minutes)


def _event_confidence(event: Event) -> float:
    return max((o.get("score", 0) for o in (event.objects or [])), default=0.5)


def refresh_priority_and_sla(incident: Incident, confidence: float) -> None:
    incident.priority_score = compute_priority(
        incident.severity, incident.kind, confidence
    )
    incident.sla_due_at = sla_due(incident.severity, incident.opened_at)


def pg_advisory_supported(db: AsyncSession) -> bool:
    """Los advisory locks solo existen en Postgres. Se decide por
    dialecto, no por excepción: en SQLite (tests) se omiten, y un fallo
    real en Postgres (conexión caída, permisos) aborta la tx en vez de
    pasar en silencio — un lock que "falla callado" dejaba la cadena/
    dedup sin serialización bajo concurrencia (auditoría 2026-11-23)."""
    return db.sync_session.get_bind().dialect.name == "postgresql"


async def link_event_to_chain(
    db: AsyncSession, event: Event, snap_sha: str | None = None
) -> str:
    """Encadena el evento al último del sitio (T33 ledger).

    Todos los eventos persistidos pasan por aquí — incluidos los
    creados server-side (reporte ciudadano, push config-only). Sin
    esta función, un prev_chain NULL rompía la secuencia para el
    siguiente evento — resuelto: la cadena es contigua por sitio."""
    from app.domains.vigilancia import evidence

    # T75/L30: serializa el encadenamiento por sitio. Sin lock, dos
    # batches concurrentes del mismo sitio leen el mismo `prev` y
    # bifurcan la cadena. Advisory lock de transacción (vive hasta el
    # commit): el FOR UPDATE sobre la fila del sitio deadlockeaba contra
    # los KEY SHARE que cada INSERT de evento toma por FK — dos escritos
    # concurrentes al mismo sitio mataban una tx con "deadlock detected"
    # → 500 al ciudadano. En SQLite (tests) pg_advisory_xact_lock no
    # existe — se omite por dialecto; en Postgres un fallo aborta la tx
    # (fail-closed, ver pg_advisory_supported).
    if pg_advisory_supported(db):
        await db.execute(
            text("SELECT pg_advisory_xact_lock(:ns, :site)"),
            {"ns": 7331, "site": event.site_id},
        )
    prev = (
        await db.execute(
            select(Event.chain_hash)
            .where(
                Event.site_id == event.site_id,
                Event.id != event.id,
            )
            .order_by(Event.id.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    chash = evidence.content_hash(
        event.camera_id,
        event.ts
        if isinstance(event.ts, datetime)
        else datetime.fromisoformat(str(event.ts)),
        event.source,
        event.objects,
        snap_sha or evidence.snapshot_sha(None),
    )
    event.prev_chain_hash = prev
    event.chain_hash = evidence.chain_link(prev, chash)
    return chash


def verify_event_signature(
    pubkey: str | None,
    signature_ed25519: str | None,
    claimed_sha256: str | None,
    recomputed_sha256: str,
) -> bool | None:
    """Verificación Ed25519 al ingerir. None = no evaluable (sin
    firma o sin pubkey pinneada); True = firma válida y el hash
    reclamado coincide con el contenido recalculado."""
    if not signature_ed25519 or not claimed_sha256:
        return None
    if not pubkey:
        return None
    from app.domains.vigilancia import evidence

    return (
        evidence.verify_ed25519(pubkey, signature_ed25519, claimed_sha256.encode())
        and claimed_sha256 == recomputed_sha256
    )


async def find_scene_duplicate(db: AsyncSession, event: Event) -> Event | None:
    """Evento reciente de la misma cámara con pHash casi idéntico."""
    if not event.snapshot_phash:
        return None
    from app.core.imaging import hamming

    cutoff = event.ts - timedelta(hours=SCENE_DEDUP_WINDOW_H)
    rows = (
        await db.execute(
            select(Event.snapshot_phash, Event.id)
            .where(
                Event.camera_id == event.camera_id,
                Event.id != event.id,
                Event.snapshot_phash.is_not(None),
                Event.ts >= cutoff,
            )
            .order_by(Event.ts.desc())
            .limit(50)
        )
    ).all()
    for ph, ev_id in rows:
        d = hamming(event.snapshot_phash, ph)
        if d is not None and d <= SCENE_DEDUP_MAX_HAMMING:
            return await db.get(Event, ev_id)
    return None


# Sources que elevan severidad a 'high' automáticamente (fusión audio+video).
_AUDIO_FUSED = {"audio_fused", "audio"}
_CRITICAL_OBJECTS = {"weapon", "gun", "knife"}  # si el edge reporta estos
# COCO no emite "vehicle" — el modelo produce car/truck/bus/motorcycle/
# bicycle; sin el mapeo `vehicle_zone` era código muerto y todo vehículo
# se registraba como `intrusion`.
_VEHICLE_CLASSES = {"vehicle", "car", "truck", "bus", "motorcycle", "bicycle"}
# C1 co-ocurrencia (spec GEO-IA): persona + contenedor transportable
# (tv/suitcase/backpack/handbag/laptop) en la misma escena = posible
# atrapamiento/hurto en curso — la misma regla aplica en ingest (objetos
# del edge) y en el feedback del detector cloud (worker).
_CONTAINER_CLASSES = {"tv", "suitcase", "backpack", "handbag", "laptop"}
# Familia infraestructural: sus incidents NO absorben detecciones y las
# detecciones no se correlacionan a ellos. Sin esta separación, un
# signal_lost abierto tragaba la intrusión real de los 5 min siguientes
# y luego se auto-resolvía — la intrusión desaparecía sin que nadie
# la viera.
_INFRA_KINDS = {"camera_signal_lost"}

_SEVERITY_RANK = {"low": 0, "med": 1, "medium": 1, "high": 2, "critical": 3}


def _kind_from_event(
    source: str, objects: list[dict] | None, audio_hits: list[dict] | None
) -> str:
    if source == "signal_lost":
        return "camera_signal_lost"
    if source in ("audio", "audio_fused") and audio_hits:
        cls = {h.get("class") for h in audio_hits}
        if "gunshot" in cls or "detonacion" in cls:
            return "gunshot"
        return "audio_alert"
    classes = {o.get("class") for o in (objects or [])}
    if classes & _CRITICAL_OBJECTS:
        return "armed_intrusion"
    if "person" in classes:
        return "intrusion"
    if classes & _VEHICLE_CLASSES:
        return "vehicle_zone"
    return "intrusion"


def cooccurrence_boost(classes: set) -> str | None:
    """Severidad elevada por combinación de clases en escena (C1).
    Devuelve la severidad boosteada o None si no hay combinación.
    critical: arma. high: persona cargando contenedor (atrapamiento)."""
    if classes & _CRITICAL_OBJECTS:
        return "critical"
    if "person" in classes and classes & _CONTAINER_CLASSES:
        return "high"
    return None


def _severity_from_event(
    sev: str, objects: list[dict] | None, audio_hits: list[dict] | None, source: str
) -> str:
    classes = {o.get("class") for o in (objects or [])}
    if classes & _CRITICAL_OBJECTS:
        return "critical"
    # C1: persona + contenedor eleva a high — antes el evento quedaba
    # en la severidad genérica del edge aunque la escena mostrara
    # a alguien llevándose un televisor.
    boost = cooccurrence_boost(classes)
    if boost == "high" and _SEVERITY_RANK.get(sev, 0) < _SEVERITY_RANK["high"]:
        return "high"
    if source in _AUDIO_FUSED:  # audio confirmado (solo o fusionado)
        return "high" if sev in ("low", "med") else sev
    # severity_tentative viene del edge — un valor fuera de rango
    # reventaba _SEVERITY_RANK[new_sev] con KeyError en la correlación.
    return sev if sev in _SEVERITY_RANK else "low"


async def create_or_correlate_incident(
    db: AsyncSession, event: Event, camera: Camera
) -> tuple[Incident | None, bool, bool]:
    """Agrupa el evento a un incident abierto del sitio o crea uno nuevo.

    Devuelve (incident, created, escalated). `escalated`=True cuando un
    evento correlacionado elevó la severidad — el caller despacha alerta
    al owner solo en create o escalate (evita spam por cada evento).
    `incident` puede ser None si el evento es duplicado de escena y el
    incidente original ya cerró (el evento queda `correlated`).
    el tracking cross-cámara por atributos llega en T20.
    """
    # T65: misma escena → se enlaza al incidente original (si sigue
    # abierto) o se registra como correlated sin abrir uno nuevo.
    dup = await find_scene_duplicate(db, event)
    if dup is not None:
        inc = (
            await db.execute(
                select(Incident)
                .join(
                    IncidentEvent,
                    IncidentEvent.incident_id == Incident.id,
                )
                .where(
                    IncidentEvent.event_id == dup.id,
                    Incident.status.in_(["open", "tracking"]),
                )
                .order_by(Incident.opened_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if inc is not None:
            db.add(IncidentEvent(incident_id=inc.id, event_id=event.id))
            return inc, False, False
        event.status = "correlated"
        return None, False, False

    new_kind = _kind_from_event(event.source, event.objects, event.audio_hits)
    cutoff = datetime.now(UTC) - timedelta(minutes=CORRELATION_WINDOW_MIN)
    # "Incidente activo" = abierto Y con actividad reciente (último
    # evento enlazado dentro de la ventana). Antes se correlacionaba
    # por opened_at: un incidente vivo solo absorbía eventos durante
    # sus primeros 5 min — una cámara obstruida/lluvia de events
    # abría un incidente nuevo cada ráfaga (storming).
    active_subq = (
        select(func.max(Event.ts))
        .join(IncidentEvent, IncidentEvent.event_id == Event.id)
        .where(IncidentEvent.incident_id == Incident.id)
        .correlate(Incident)
        .scalar_subquery()
    )
    q = (
        select(Incident)
        .where(
            Incident.site_id == event.site_id,
            Incident.status.in_(["open", "tracking"]),
            active_subq >= cutoff,
            # Correlación por familia: los incidents de infraestructura
            # solo absorben eventos de infraestructura.
            Incident.kind.in_(_INFRA_KINDS)
            if new_kind in _INFRA_KINDS
            else ~Incident.kind.in_(_INFRA_KINDS),
        )
        .order_by(Incident.opened_at.desc())
        .limit(1)
    )
    existing = (await db.execute(q)).scalar_one_or_none()
    if existing:
        db.add(IncidentEvent(incident_id=existing.id, event_id=event.id))
        # Escalamiento por correlación: un evento posterior más grave
        # (p.ej. audio_fused sobre un IVS) eleva severidad/tipo del incidente.
        escalated = False
        new_sev = _severity_from_event(
            event.severity_tentative, event.objects, event.audio_hits, event.source
        )
        if _SEVERITY_RANK[new_sev] > _SEVERITY_RANK.get(existing.severity, 0):
            existing.severity = new_sev
            escalated = True
            if new_kind in ("gunshot", "audio_alert", "armed_intrusion"):
                existing.kind = new_kind
            refresh_priority_and_sla(existing, _event_confidence(event))
        return existing, False, escalated

    if new_kind == "camera_signal_lost":
        flap = await _recent_resolved_signal_incident(db, event)
        if flap is not None:
            flap.status = "open"
            flap.resolved_at = None
            db.add(IncidentEvent(incident_id=flap.id, event_id=event.id))
            # created/escalated=False → sin nueva alerta: es la misma
            # cámara inestable, no un episodio nuevo.
            return flap, False, False

    site = await db.get(Site, event.site_id)
    incident = Incident(
        site_id=event.site_id,
        geom=camera.geom,
        kind=new_kind,
        severity=_severity_from_event(
            event.severity_tentative, event.objects, event.audio_hits, event.source
        ),
        first_event_id=event.id,
        district_code=site.district_code if site else None,
    )
    db.add(incident)
    await db.flush()
    refresh_priority_and_sla(incident, _event_confidence(event))
    db.add(IncidentEvent(incident_id=incident.id, event_id=event.id))
    await _link_federated_group(db, incident, camera, site)
    return incident, True, True


async def _link_federated_group(
    db: AsyncSession, incident: Incident, camera: Camera, site: Site | None
) -> None:
    """Marca `federated_group` si hay incidentes vecinos opted-in del
    mismo tipo de amenaza en la ventana de correlación.

    Reglas de privacidad: ambos sitios deben tener municipal_opt_in —
    un incidente de casa no-consentida jamás entra a un cluster
    municipal. La infraestructura (signal_lost) nunca federada.
    """
    family = _fed_family(incident.kind)
    if family is None or not site or not site.municipal_opt_in:
        return
    ref = camera.geom if camera and camera.geom is not None else site.geom
    if ref is None:
        return
    from geoalchemy2 import WKTElement
    from geoalchemy2.shape import to_shape

    shp = to_shape(ref)
    point = WKTElement(f"POINT({shp.x} {shp.y})", srid=4326)
    cutoff = datetime.now(UTC) - timedelta(minutes=CORRELATION_WINDOW_MIN)
    kinds = [k for k, f in _FED_FAMILY.items() if f == family]
    # actividad reciente = último evento enlazado dentro de la ventana
    last_ev = (
        select(func.max(Event.ts))
        .join(IncidentEvent, IncidentEvent.event_id == Event.id)
        .where(IncidentEvent.incident_id == Incident.id)
        .correlate(Incident)
        .scalar_subquery()
    )
    q = (
        select(Incident)
        .join(Site, Incident.site_id == Site.id)
        .where(
            Incident.id != incident.id,
            Incident.site_id != incident.site_id,
            Incident.status.in_(["open", "tracking"]),
            Incident.kind.in_(kinds),
            Site.municipal_opt_in.is_(True),
            Site.district_code == site.district_code,
            last_ev >= cutoff,
            func.ST_DWithin(
                Incident.geom.cast(Geography), point, FEDERATED_RADIUS_M
            ),
        )
        .order_by(Incident.opened_at)
        .limit(5)
    )
    neighbors = (await db.execute(q)).scalars().all()
    if not neighbors:
        incident.federated_group = f"fed:{incident.id}"
        return
    # Reusa el grupo del vecino más antiguo; los que no tengan grupo
    # propio se alinean al grupo resultante (backfill perezoso).
    group = next(
        (n.federated_group for n in neighbors if n.federated_group), None
    ) or f"fed:{neighbors[0].id}"
    incident.federated_group = group
    for n in neighbors:
        if not n.federated_group:
            n.federated_group = group


async def _recent_resolved_signal_incident(
    db: AsyncSession, event: Event
) -> Incident | None:
    """Último incident `camera_signal_lost` de ESTA cámara resuelto
    dentro de SIGNAL_FLAP_WINDOW — el episodio de flap al que se
    re-incorpora un nuevo signal_lost en vez de abrir otro incidente."""
    q = (
        select(Incident)
        .join(IncidentEvent, IncidentEvent.incident_id == Incident.id)
        .join(Event, IncidentEvent.event_id == Event.id)
        .where(
            Incident.kind == "camera_signal_lost",
            Incident.status == "resolved",
            Incident.resolved_at >= datetime.now(UTC) - SIGNAL_FLAP_WINDOW,
            Event.camera_id == event.camera_id,
        )
        .order_by(Incident.resolved_at.desc())
        .limit(1)
    )
    return (await db.execute(q)).scalar_one_or_none()


async def resolve_signal_incidents(db: AsyncSession, camera: Camera) -> int:
    """T68: cierra los incidents `camera_signal_lost` abiertos que
    referencian eventos de esta cámara (el VideoLoss Stop del XVR)."""
    q = (
        select(Incident)
        .join(IncidentEvent, IncidentEvent.incident_id == Incident.id)
        .join(Event, IncidentEvent.event_id == Event.id)
        .where(
            Incident.kind == "camera_signal_lost",
            Incident.status.in_(["open", "tracking"]),
            Event.camera_id == camera.id,
        )
    )
    rows = (await db.execute(q)).scalars().all()
    for inc in rows:
        inc.status = "resolved"
        inc.resolved_at = datetime.now(UTC)
    return len(rows)


async def queue_for_verification(
    db: AsyncSession, event: Event, priority: int = 50
) -> None:
    """Eventos de severidad alta/crítica pasan por verificación humana (R26)."""
    event.status = "verifying"
    db.add(VerifyQueue(event_id=event.id, priority=priority))


async def dispatch_owner_alert(
    db: AsyncSession, site: Site, incident: Incident, camera: Camera
) -> None:
    """Alerta al propietario del sitio (WhatsApp vía comms-gateway +
    push Expo a sus dispositivos, R23)."""
    # Fallback: el teléfono de Perfil (UserProfile.phone) sirve cuando
    # el sitio no definió contact_phone — antes el campo del perfil
    # era decorativo y las alertas morían en silencio.
    phone = site.contact_phone
    if not phone and site.owner_user_id:
        phone = (
            await db.execute(
                select(UserProfile.phone).where(
                    UserProfile.sub == str(site.owner_user_id),
                    UserProfile.phone.is_not(None),
                )
            )
        ).scalar_one_or_none()
    if not phone:
        log.info("incident %s: sitio sin contact_phone, solo registro", incident.id)
    else:
        await _dispatch_owner_whatsapp(db, site, incident, camera, phone)
    await _dispatch_owner_push(db, site, incident, camera)


async def _dispatch_owner_whatsapp(
    db: AsyncSession,
    site: Site,
    incident: Incident,
    camera: Camera,
    phone: str,
) -> None:
    alert = Alert(
        incident_id=incident.id,
        channel="whatsapp",
        recipient=phone,
        payload={
            "kind": incident.kind,
            "severity": incident.severity,
            "camera": camera.name,
            "site": site.name,
        },
    )
    db.add(alert)
    await db.flush()
    try:
        await CommsClient().send_whatsapp(
            phone,
            f"[Amasuia] Alerta en {site.name}: {incident.kind} "
            f"(severidad {incident.severity}) — cámara {camera.name}.",
        )
        alert.status = "sent"
        alert.sent_at = datetime.now(UTC)
    except Exception as e:
        log.warning("fallo despacho WA incident %s: %s", incident.id, e)
        alert.status = "failed"


async def _dispatch_owner_push(
    db: AsyncSession, site: Site, incident: Incident, camera: Camera
) -> None:
    """Push Expo a los dispositivos registrados del owner. Cada token
    genera su propia fila Alert (audit); los tokens que Expo reporta
    como DeviceNotRegistered se desactivan para no reintentar."""
    if not site.owner_user_id:
        return
    tokens = (
        (
            await db.execute(
                select(DeviceToken).where(
                    DeviceToken.user_id == str(site.owner_user_id),
                    DeviceToken.disabled_at.is_(None),
                )
            )
        )
        .scalars()
        .all()
    )
    if not tokens:
        return
    dead = await send_push(
        [t.token for t in tokens],
        f"Alerta en {site.name}",
        f"{incident.kind} — {camera.name} (severidad {incident.severity})",
        data={"type": "incident", "incident_id": incident.id},
    )
    now = datetime.now(UTC)
    for t in tokens:
        failed = t.token in dead
        if failed:
            t.disabled_at = now
        db.add(
            Alert(
                incident_id=incident.id,
                channel="push",
                recipient=t.token,
                status="failed" if failed else "sent",
                sent_at=None if failed else now,
                payload={
                    "kind": incident.kind,
                    "severity": incident.severity,
                    "camera": camera.name,
                    "site": site.name,
                },
            )
        )
