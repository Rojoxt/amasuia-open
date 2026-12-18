"""Watchdog de flota (T42/R40): salud por dispositivo.

Corre como tarea periódica en el lifespan de la app (ver main.py) y
expone `GET /vigilancia/staff/fleet/` para diagnóstico:

- agente sin heartbeat > OFFLINE_AFTER_S        → status 'offline'
- agente vivo con cámaras sin eventos > N días  → status 'degraded'
- telemetría reportada por el edge (caps del heartbeat: disco lleno,
  load alto)                                            → issue en fleet

La remediación remota (reboot CGI, re-arm) no es posible push — el
edge es outbound-only; la mitigación llega por `edge/config/` y la
guía física queda documentada en `issues[].remediation`.
"""

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.vigilancia.models import (
    Agent,
    Alert,
    Camera,
    Event,
    PendingClip,
    Site,
    UserProfile,
)

log = logging.getLogger(__name__)

OFFLINE_AFTER_S = 180  # ~6 heartbeats de 30s perdidos
PROVISIONING_GRACE_S = 1800  # instalar el box toma minutos — no alarmar antes
MUTE_AFTER_D = 3  # cámara activa sin eventos >3 días = "muda"
PENDING_CLIP_STALE_H = 24  # clip subido cuyo evento nunca llegó
SWEEP_INTERVAL_S = 60
NOTIFY_INTERVAL_S = 300  # cadencia mínima entre barridos de notificación
NOTIFY_COOLDOWN_S = 86400  # el mismo issue no re-notifica en 24h
RETRY_FAILED_AFTER_S = 3600  # un intento fallido suprime solo 1h
STAFF_OFFLINE_ALERT_S = 3600  # edge offline >1h escala al equipo interno


def _agent_issues(agent: Agent, now: datetime) -> list[dict]:
    """Problemas detectables con la telemetría del heartbeat."""
    issues: list[dict] = []
    if agent.status == "decommissioned" or agent.decommissioned_at:
        return issues
    caps = agent.caps or {}
    tele = caps.get("telemetry") or {}
    never_seen = agent.last_seen_at is None
    # Grace de aprovisionamiento: un agente recién creado que aún no
    # conecta está en instalación normal — alertar "sin heartbeat" en
    # ese gap es falso positivo (observado en prod: WhatsApp de alarma
    # durante el primer pairing del usuario). El 401-loop (key
    # retirada) NO tiene grace: ese edge no se recupera solo.
    in_grace = (
        never_seen
        and agent.stale_key_seen_at is None
        and agent.created_at is not None
        and now - agent.created_at < timedelta(seconds=PROVISIONING_GRACE_S)
    )
    if not in_grace and (
        never_seen or now - agent.last_seen_at > timedelta(seconds=OFFLINE_AFTER_S)
    ):
        # 401-loop: si tras el último contacto bueno el edge solo ha
        # presentado su key retirada, no está "sin internet" — está
        # desvinculado y NUNCA volverá solo. Diagnóstico distinto,
        # remediación distinta (observado en prod: 342×401 en 3h
        # reportados como 'sin heartbeat — verifica energía').
        unlinked = agent.stale_key_seen_at is not None and (
            agent.last_seen_at is None or agent.stale_key_seen_at > agent.last_seen_at
        )
        if unlinked:
            issues.append(
                {
                    "kind": "edge_unlinked",
                    "detail": "el edge presenta una device key retirada "
                    "(pairing obsoleto) — está desvinculado",
                    "remediation": "web → Mi cuenta → Vincular equipo: "
                    "generar código nuevo y actualizar pairing.json "
                    "en el box; no se recupera solo",
                }
            )
        else:
            issues.append(
                {
                    "kind": "edge_offline",
                    "detail": "sin heartbeat",
                    "remediation": "verificar energía/internet del box; "
                    "power-cycle físico si persiste",
                }
            )
    disk = tele.get("disk_pct")
    if isinstance(disk, (int, float)) and disk >= 90:
        issues.append(
            {
                "kind": "disk_full",
                "detail": f"disco al {disk:.0f}%",
                "remediation": "limpiar clips locales del edge",
            }
        )
    load = tele.get("load_1m")
    if isinstance(load, (int, float)) and load >= 8:
        issues.append(
            {
                "kind": "high_load",
                "detail": f"load_1m={load}",
                "remediation": "revisar procesos del edge; posible bucle de listeners",
            }
        )
    return issues


async def sweep(db: AsyncSession) -> dict:
    """Transiciones de estado por heartbeat stale. Idempotente."""
    now = datetime.now(UTC)
    cutoff = now - timedelta(seconds=OFFLINE_AFTER_S)
    agents = (
        (await db.execute(select(Agent).where(Agent.decommissioned_at.is_(None))))
        .scalars()
        .all()
    )
    went_offline = recovered = 0
    for a in agents:
        stale = a.last_seen_at is None or a.last_seen_at < cutoff
        if stale and a.status in ("online", "degraded", "provisioning"):
            # 'provisioning' sin primer heartbeat también es offline
            # para efectos operativos — pero conservamos el flag.
            if a.status != "provisioning":
                a.status = "offline"
                went_offline += 1
        elif not stale and a.status == "offline":
            a.status = "online"  # el heartbeat también lo hace; red de seguridad
            recovered += 1
    if went_offline or recovered:
        await db.commit()
        log.info(
            "watchdog: %s agentes cayeron, %s recuperados",
            went_offline,
            recovered,
        )
    return {"went_offline": went_offline, "recovered": recovered}


async def assess_fleet(
    db: AsyncSession, districts: frozenset[str] | None = None
) -> list[dict]:
    """Diagnóstico completo: agentes + cámaras mudas por sitio.

    `districts` aplica el scope de autoridad: None = flota completa
    (plataforma), conjunto = solo sitios de esos distritos (vacío =
    sin agentes — fail closed)."""
    now = datetime.now(UTC)
    q = select(Agent).order_by(Agent.site_id, Agent.id)
    if districts is not None:
        q = q.join(Site, Agent.site_id == Site.id).where(
            Site.district_code.in_(districts)
        )
    agents = (await db.execute(q)).scalars().all()
    # último evento por cámara (para detectar "cámara muda")
    last_events = dict(
        (
            await db.execute(
                select(Event.camera_id, func.max(Event.ts)).group_by(Event.camera_id)
            )
        ).all()
    )
    # clips huérfanos: subieron pero su evento nunca se ingestó —
    # el PendingClip quedaría invisible para siempre sin esta señal
    clip_cutoff = now - timedelta(hours=PENDING_CLIP_STALE_H)
    stale_clips = dict(
        (
            await db.execute(
                select(PendingClip.camera_id, func.count())
                .where(PendingClip.created_at < clip_cutoff)
                .group_by(PendingClip.camera_id)
            )
        ).all()
    )
    out = []
    for a in agents:
        cameras = (
            (
                await db.execute(
                    select(Camera).where(
                        Camera.site_id == a.site_id,
                        Camera.status == "active",
                    )
                )
            )
            .scalars()
            .all()
        )
        issues = _agent_issues(a, now)
        muted = []
        for cam in cameras:
            last = last_events.get(cam.id)
            if last is None or now - last > timedelta(days=MUTE_AFTER_D):
                muted.append(cam.id)
        if muted and a.status == "online":
            issues.append(
                {
                    "kind": "camera_muted",
                    "detail": f"cámaras sin eventos >{MUTE_AFTER_D}d: {muted}",
                    "remediation": "verificar credenciales/stream de la "
                    "cámara; httpd del equipo puede estar colgado "
                    "(power-cycle)",
                }
            )
        orphaned = sum(stale_clips.get(cam.id, 0) for cam in cameras)
        if orphaned and a.status == "online":
            issues.append(
                {
                    "kind": "pending_clip_stale",
                    "detail": f"{orphaned} clip(s) sin evento >{PENDING_CLIP_STALE_H}h",
                    "remediation": "el evento probablemente se perdió "
                    "en el buffer del edge; revisar logs del agente",
                }
            )
        out.append(
            {
                "agent_id": a.id,
                "site_id": a.site_id,
                "kind": a.kind,
                "status": a.status,
                "last_seen_at": a.last_seen_at.isoformat() if a.last_seen_at else None,
                "cameras": len(cameras),
                "issues": issues,
                "healthy": not issues,
            }
        )
    return out


async def notify_owners(db: AsyncSession) -> dict:
    """Aviso watchdog→propietario (T45): um WhatsApp por site com os
    issues novos da varredura — dedup por (agente, tipo de issue) em
    24h via linhas de Alert (que também servem de trilha de envio)."""
    from app.core.comms_client import CommsClient

    fleet = await assess_fleet(db)
    cooldown = datetime.now(UTC) - timedelta(seconds=NOTIFY_COOLDOWN_S)
    notified = skipped = 0
    client = CommsClient()
    for f in fleet:
        new_issues = []
        for issue in f["issues"]:
            key = f"wd:{f['agent_id']}:{issue['kind']}"
            # Dedup consistente con notify_staff: lo que suprime 24h es
            # el envío EXITOSO. Un intento fallido suprime solo 1h —
            # la fila 'failed' de ayer no puede silenciar el aviso de
            # hoy (lección: edge del piloto 8 días caído sin WhatsApp
            # porque las filas failed tapaban el reintento), pero un
            # fallo permanente tampoco inunda la tabla cada 5 minutos.
            base = select(Alert).where(
                Alert.channel == "whatsapp",
                Alert.payload["watchdog_key"].astext == key,
            )
            recent_sent = (
                await db.execute(
                    base.where(
                        Alert.created_at > cooldown,
                        Alert.status == "sent",
                    )
                )
            ).scalar_one_or_none()
            recent_any = (
                await db.execute(
                    base.where(
                        Alert.created_at
                        > datetime.now(UTC) - timedelta(seconds=RETRY_FAILED_AFTER_S)
                    )
                )
            ).scalar_one_or_none()
            if recent_sent or recent_any:
                skipped += 1
            else:
                new_issues.append((key, issue))
        if not new_issues:
            continue
        site = await db.get(Site, f["site_id"])
        phone = (site and site.contact_phone) or None
        if not phone and site and site.owner_user_id:
            phone = (
                await db.execute(
                    select(UserProfile.phone).where(
                        UserProfile.sub == str(site.owner_user_id),
                        UserProfile.phone.is_not(None),
                    )
                )
            ).scalar_one_or_none()
        alerts = []
        for key, issue in new_issues:
            alert = Alert(
                incident_id=None,
                channel="whatsapp",
                recipient=phone or "-",
                payload={
                    "watchdog_key": key,
                    "kind": issue["kind"],
                    "detail": issue["detail"],
                    "site_id": f["site_id"],
                },
            )
            db.add(alert)
            alerts.append(alert)
        if not site or not phone:
            for alert in alerts:
                alert.status = "failed"
            continue
        try:
            text = (
                f"[Amasuia] {site.name}: "
                + "; ".join(
                    f"{i['detail']} ({i['remediation']})" for _, i in new_issues
                )
                + "."
            )
            await client.send_whatsapp(phone, text)
            for alert in alerts:
                alert.status = "sent"
                alert.sent_at = datetime.now(UTC)
            notified += 1
        except Exception as e:
            log.warning("watchdog: falha ao notificar site %s: %s", site.id, e)
            for alert in alerts:
                alert.status = "failed"
    if notified or skipped:
        await db.commit()
    return {"notified_sites": notified, "issues_skipped": skipped}


def _staff_worthy(f: dict, issue: dict, now: datetime) -> bool:
    """Filtra qué issues escalan al equipo interno (vs. solo owner).

    El owner recibe todo lo que le es accionable; el equipo AmasuIA
    recibe lo que amenaza el servicio o la evidencia y requiere
    operación interna — un edge que lleva >1h caído ya no es un
    problema doméstico del vecino, es un incidente de flota.
    """
    kind = issue["kind"]
    if kind == "edge_unlinked":
        return True  # nunca se recupera solo — inmediato
    if kind == "edge_offline":
        if f["last_seen_at"] is None:
            return True  # provisioning roto — nunca hubo contacto
        last = datetime.fromisoformat(f["last_seen_at"])
        return (now - last) > timedelta(seconds=STAFF_OFFLINE_ALERT_S)
    return kind in ("pending_clip_stale", "camera_muted")


async def notify_staff(db: AsyncSession) -> dict:
    """Alerta interna de flota (ops): un WhatsApp consolidado por
    miembro del equipo con los issues críticos nuevos — el watchdog
    avisa al owner, pero alguien de AmasuIA tiene que actuar (lección
    del piloto: 21k eventos sin custodia por falta de seguimiento).

    Dedup por (teléfono, agente, tipo de issue) en 24h vía filas de
    Alert — mismo patrón que notify_owners. Vacío en config = no-op.
    """
    from app.config import settings
    from app.core.comms_client import CommsClient

    phones = [p.strip() for p in settings.staff_alert_phones.split(",") if p.strip()]
    if not phones:
        return {"notified": 0, "disabled": True}

    now = datetime.now(UTC)
    fleet = await assess_fleet(db)
    cooldown = now - timedelta(seconds=NOTIFY_COOLDOWN_S)
    client = CommsClient()

    # todos los issues que ameritan escalado interno en este barrido
    worthy: list[tuple[str, dict, dict]] = []  # (key, f, issue)
    for f in fleet:
        for issue in f["issues"]:
            if _staff_worthy(f, issue, now):
                key = f"wdi:{f['agent_id']}:{issue['kind']}"
                worthy.append((key, f, issue))
    if not worthy:
        return {"notified": 0}

    # dedup por (teléfono, clave): si el envío a un miembro falló, su
    # retry no lo bloquea el éxito de otro — cada uno tiene su trail
    notified = 0
    total_new = 0
    for phone in phones:
        new_for_phone = []
        for key, f, issue in worthy:
            recent = (
                await db.execute(
                    select(Alert).where(
                        Alert.channel == "whatsapp",
                        Alert.recipient == phone,
                        Alert.created_at > cooldown,
                        Alert.payload["watchdog_key"].astext == key,
                        Alert.status == "sent",
                    )
                )
            ).scalar_one_or_none()
            if recent is None:
                new_for_phone.append((key, f, issue))
        if not new_for_phone:
            continue
        total_new += len(new_for_phone)
        body = "[AmasuIA OPS] Flota: " + "; ".join(
            f"site {f['site_id']} — {i['detail']}" for _, f, i in new_for_phone
        )
        body = body[:900]  # límite prudente de WhatsApp

        alerts = []
        for key, f, issue in new_for_phone:
            alert = Alert(
                incident_id=None,
                channel="whatsapp",
                recipient=phone,
                payload={
                    "watchdog_key": key,
                    "kind": issue["kind"],
                    "detail": issue["detail"],
                    "site_id": f["site_id"],
                    "internal": True,
                },
            )
            db.add(alert)
            alerts.append(alert)
        try:
            await client.send_whatsapp(phone, body)
            for alert in alerts:
                alert.status = "sent"
                alert.sent_at = now
            notified += 1
        except Exception as e:
            log.warning("watchdog staff: fallo al avisar %s: %s", phone, e)
            for alert in alerts:
                alert.status = "failed"
    await db.commit()
    return {"notified": notified, "issues": total_new}
