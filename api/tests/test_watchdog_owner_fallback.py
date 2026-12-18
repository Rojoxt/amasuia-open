"""Fallback de teléfono en watchdog.notify_owners.

Lección del piloto (16-dic): Casa Joval llevaba 8 días con el edge
caído sin que el dueño recibiera ni un WhatsApp — el sitio no tiene
contact_phone pero el PERFIL del dueño sí tiene teléfono. Las alertas
de incidentes ya hacían el fallback site→perfil; el watchdog no, así
que el aviso de edge caído moría en silencio. Misma regla en ambos.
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


def _profile(db, sub, phone):
    from app.domains.vigilancia.models import UserProfile

    p = UserProfile(sub=sub, phone=phone)
    db.add(p)
    return p


async def test_owner_fallback_to_profile_phone(db, monkeypatch):
    """Sitio sin contact_phone: el aviso llega al teléfono del perfil."""
    from app.core.comms_client import CommsClient
    from app.domains.vigilancia import watchdog
    from app.domains.vigilancia.models import Alert

    sent = []

    async def _ok(self, phone, text):
        sent.append((phone, text))
        return {}

    monkeypatch.setattr(CommsClient, "send_whatsapp", _ok)

    site, _ = await _site(db, phone=None)  # sitio SIN teléfono
    _profile(db, "citizen-test-1", "+51987654321")
    await db.commit()
    a = _agent(
        site,
        status="offline",
        last_seen_at=datetime.now(UTC) - timedelta(hours=2),
    )
    db.add(a)
    await db.commit()

    res = await watchdog.notify_owners(db)
    assert res["notified_sites"] == 1
    assert len(sent) == 1
    assert sent[0][0] == "+51987654321"  # el del perfil, no "-"
    alerts = (await db.execute(select(Alert))).scalars().all()
    assert all(al.status == "sent" for al in alerts)
    assert alerts[0].recipient == "+51987654321"


async def test_site_phone_wins_over_profile(db, monkeypatch):
    """contact_phone del sitio tiene prioridad — es el override explícito."""
    from app.core.comms_client import CommsClient
    from app.domains.vigilancia import watchdog

    sent = []

    async def _ok(self, phone, text):
        sent.append((phone, text))
        return {}

    monkeypatch.setattr(CommsClient, "send_whatsapp", _ok)

    site, _ = await _site(db, phone="+51911111111")
    _profile(db, "citizen-test-1", "+51922222222")
    await db.commit()
    a = _agent(
        site,
        status="offline",
        last_seen_at=datetime.now(UTC) - timedelta(hours=2),
    )
    db.add(a)
    await db.commit()

    await watchdog.notify_owners(db)
    assert sent[0][0] == "+51911111111"


async def test_no_phone_anywhere_still_fails_loud(db, monkeypatch):
    """Sin teléfono en sitio ni perfil: la alerta queda 'failed' en el
    trail — el silencio es visible para ops, nunca una pérdida muda."""
    from app.core.comms_client import CommsClient
    from app.domains.vigilancia import watchdog
    from app.domains.vigilancia.models import Alert

    sent = []

    async def _ok(self, phone, text):
        sent.append((phone, text))
        return {}

    monkeypatch.setattr(CommsClient, "send_whatsapp", _ok)

    site, _ = await _site(db, phone=None)  # sin perfil siquiera
    a = _agent(
        site,
        status="offline",
        last_seen_at=datetime.now(UTC) - timedelta(hours=2),
    )
    db.add(a)
    await db.commit()

    res = await watchdog.notify_owners(db)
    assert res["notified_sites"] == 0
    assert sent == []
    alerts = (await db.execute(select(Alert))).scalars().all()
    assert len(alerts) >= 1
    assert all(al.status == "failed" for al in alerts)


def _wd_alert(db, agent_id, kind, status, age_h):
    """Fila de Alert histórica del watchdog con la edad dada."""
    from app.domains.vigilancia.models import Alert

    al = Alert(
        incident_id=None,
        channel="whatsapp",
        recipient="+51900000000",
        payload={
            "watchdog_key": f"wd:{agent_id}:{kind}",
            "kind": kind,
            "detail": "x",
            "site_id": 1,
        },
        status=status,
    )
    db.add(al)
    return al


async def test_failed_alert_does_not_suppress_retry(db, monkeypatch):
    """Una alerta FAILED de hace 2h no silencia el aviso: el fallo de
    ayer no puede tapar el aviso de hoy (lección de los 8 días del
    piloto). Reintento acotado — tras 1h el aviso vuelve a salir."""
    from app.core.comms_client import CommsClient
    from app.domains.vigilancia import watchdog

    sent = []

    async def _ok(self, phone, text):
        sent.append((phone, text))
        return {}

    monkeypatch.setattr(CommsClient, "send_whatsapp", _ok)

    site, _ = await _site(db, phone=None)
    _profile(db, "citizen-test-1", "+51987654321")
    a = _agent(
        site,
        status="offline",
        last_seen_at=datetime.now(UTC) - timedelta(hours=3),
    )
    db.add(a)
    await db.flush()
    al = _wd_alert(db, a.id, "edge_offline", "failed", 2)
    await db.flush()
    # la edad se fija directo — created_at tiene default de servidor
    from sqlalchemy import update

    from app.domains.vigilancia.models import Alert

    await db.execute(
        update(Alert)
        .where(Alert.id == al.id)
        .values(created_at=datetime.now(UTC) - timedelta(hours=2))
    )
    await db.commit()

    res = await watchdog.notify_owners(db)
    assert res["notified_sites"] == 1
    assert len(sent) == 1


async def test_sent_alert_suppresses_24h(db, monkeypatch):
    """Una alerta SENT de hace 2h sí suprime — el dedup anti-spam
    cuenta los éxitos, no los fracasos."""
    from app.core.comms_client import CommsClient
    from app.domains.vigilancia import watchdog

    sent = []

    async def _ok(self, phone, text):
        sent.append((phone, text))
        return {}

    monkeypatch.setattr(CommsClient, "send_whatsapp", _ok)

    site, _ = await _site(db, phone=None)
    _profile(db, "citizen-test-1", "+51987654321")
    a = _agent(
        site,
        status="offline",
        last_seen_at=datetime.now(UTC) - timedelta(hours=3),
    )
    db.add(a)
    await db.flush()
    al = _wd_alert(db, a.id, "edge_offline", "sent", 2)
    await db.flush()
    from sqlalchemy import update

    from app.domains.vigilancia.models import Alert

    await db.execute(
        update(Alert)
        .where(Alert.id == al.id)
        .values(created_at=datetime.now(UTC) - timedelta(hours=2))
    )
    await db.commit()

    res = await watchdog.notify_owners(db)
    assert res["notified_sites"] == 0
    assert sent == []


async def test_failed_alert_within_1h_still_suppresses(db, monkeypatch):
    """Reintento acotado: un fallo de hace 30 min aún suprime — sin
    esto un fallo permanente inundaría la tabla cada 5 minutos."""
    from app.core.comms_client import CommsClient
    from app.domains.vigilancia import watchdog

    sent = []

    async def _ok(self, phone, text):
        sent.append((phone, text))
        return {}

    monkeypatch.setattr(CommsClient, "send_whatsapp", _ok)

    site, _ = await _site(db, phone=None)
    _profile(db, "citizen-test-1", "+51987654321")
    a = _agent(
        site,
        status="offline",
        last_seen_at=datetime.now(UTC) - timedelta(hours=3),
    )
    db.add(a)
    await db.flush()
    al = _wd_alert(db, a.id, "edge_offline", "failed", 0)
    await db.flush()
    from sqlalchemy import update

    from app.domains.vigilancia.models import Alert

    await db.execute(
        update(Alert)
        .where(Alert.id == al.id)
        .values(created_at=datetime.now(UTC) - timedelta(minutes=30))
    )
    await db.commit()

    res = await watchdog.notify_owners(db)
    assert res["notified_sites"] == 0
    assert sent == []
