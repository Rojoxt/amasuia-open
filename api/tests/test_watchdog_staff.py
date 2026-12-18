"""Alertas internas de flota (ops) — watchdog.notify_staff.

El watchdog ya avisaba al owner; la lección del piloto (21k eventos sin
custodia por falta de seguimiento interno) es que alguien de AmasuIA
tiene que actuar. Estos tests cubren el escalado al equipo.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select


async def _site(db, owner="citizen-test-1", phone=None):
    from app.domains.vigilancia.models import Camera, Site

    site = Site(owner_user_id=owner, name="Casa", type="home", contact_phone=phone)
    db.add(site)
    await db.flush()
    cam = Camera(site_id=site.id, name="Sala", brand="ezviz", status="active")
    db.add(cam)
    await db.commit()
    return site, cam


def _agent(site, **kw):
    from app.domains.vigilancia.models import Agent

    return Agent(site_id=site.id, device_key_hash="k" * 64, **kw)


async def test_staff_disabled_without_phones(db, monkeypatch):
    """Sin STAFF_ALERT_PHONES la alerta interna es no-op (fail-safe)."""
    from app.domains.vigilancia import watchdog

    monkeypatch.setattr(
        "app.config.settings.staff_alert_phones", ""
    )
    res = await watchdog.notify_staff(db)
    assert res["disabled"] is True
    assert res["notified"] == 0


async def test_staff_notified_on_edge_offline_over_1h(db, monkeypatch):
    """Edge offline >1h escala al equipo — no es problema doméstico."""
    from app.core.comms_client import CommsClient
    from app.domains.vigilancia import watchdog
    from app.domains.vigilancia.models import Alert

    sent = []

    async def _ok(self, phone, text):
        sent.append((phone, text))
        return {}

    monkeypatch.setattr(CommsClient, "send_whatsapp", _ok)
    monkeypatch.setattr(
        "app.config.settings.staff_alert_phones", "+51999000111,+51999000222"
    )

    site, _ = await _site(db, phone="+5511999999999")
    a = _agent(
        site,
        status="offline",
        last_seen_at=datetime.now(UTC) - timedelta(hours=2),
    )
    db.add(a)
    await db.commit()

    res = await watchdog.notify_staff(db)
    assert res["notified"] == 2  # ambos teléfonos del equipo
    assert len(sent) == 2
    assert "Flota" in sent[0][1]
    # dedup trail: una fila Alert por teléfono con la clave interna
    alerts = (await db.execute(select(Alert))).scalars().all()
    keys = {al.payload["watchdog_key"] for al in alerts}
    assert all(k.startswith("wdi:") for k in keys)
    assert len(alerts) == 2

    # segundo barrido en cooldown → no re-notifica
    sent.clear()
    res2 = await watchdog.notify_staff(db)
    assert res2["notified"] == 0
    assert sent == []


async def test_staff_not_notified_under_1h(db, monkeypatch):
    """Offline de 10 minutos es problema del owner, no incidente de flota."""
    from app.core.comms_client import CommsClient
    from app.domains.vigilancia import watchdog

    sent = []

    async def _ok(self, phone, text):
        sent.append((phone, text))
        return {}

    monkeypatch.setattr(CommsClient, "send_whatsapp", _ok)
    monkeypatch.setattr(
        "app.config.settings.staff_alert_phones", "+51999000111"
    )

    site, _ = await _site(db)
    a = _agent(
        site,
        status="offline",
        last_seen_at=datetime.now(UTC) - timedelta(minutes=10),
    )
    db.add(a)
    await db.commit()

    res = await watchdog.notify_staff(db)
    assert res["notified"] == 0
    assert sent == []


async def test_staff_unlinked_alerts_immediately(db, monkeypatch):
    """edge_unlinked no espera 1h — nunca se recupera solo."""
    from app.core.comms_client import CommsClient
    from app.domains.vigilancia import watchdog

    sent = []

    async def _ok(self, phone, text):
        sent.append((phone, text))
        return {}

    monkeypatch.setattr(CommsClient, "send_whatsapp", _ok)
    monkeypatch.setattr(
        "app.config.settings.staff_alert_phones", "+51999000111"
    )

    site, _ = await _site(db)
    now = datetime.now(UTC)
    a = _agent(
        site,
        status="offline",
        last_seen_at=now - timedelta(minutes=5),
        stale_key_seen_at=now - timedelta(minutes=1),  # 401-loop posterior
    )
    db.add(a)
    await db.commit()

    res = await watchdog.notify_staff(db)
    assert res["notified"] == 1
    assert "desvinculado" in sent[0][1]


async def test_staff_failure_marks_alert_failed(db, monkeypatch):
    """Gateway caído → filas failed, sin excepción (fail-soft)."""
    from app.core.comms_client import CommsClient
    from app.domains.vigilancia import watchdog
    from app.domains.vigilancia.models import Alert

    async def _boom(self, phone, text):
        raise RuntimeError("gateway down")

    monkeypatch.setattr(CommsClient, "send_whatsapp", _boom)
    monkeypatch.setattr(
        "app.config.settings.staff_alert_phones", "+51999000111"
    )

    site, _ = await _site(db)
    a = _agent(
        site,
        status="offline",
        last_seen_at=datetime.now(UTC) - timedelta(hours=3),
    )
    db.add(a)
    await db.commit()

    res = await watchdog.notify_staff(db)
    assert res["notified"] == 0
    alerts = (await db.execute(select(Alert))).scalars().all()
    assert len(alerts) == 1
    assert alerts[0].status == "failed"
