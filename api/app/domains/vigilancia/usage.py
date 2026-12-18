"""Medición de uso por cámara (T48): bytes y eventos reales.

Los contadores viven en `camera.caps['usage']` — sin tabla nueva:
las fuentes de consumo (ingest de eventos, snapshots, clips,
live-frames) llaman `bump()` con los bytes que realmente movieron.

`bytes_today/events_today` se resetean al cambiar el día UTC;
`bytes_total/events_total` acumulan desde la instalación. Con eso
N2 deja de ser estimado de catálogo: GET /vigilancia/usage/my/ y
GET /vigilancia/staff/usage/ devuelven GB/mes proyectado por cámara.
"""

from datetime import UTC, datetime

from app.domains.vigilancia.models import Camera


def bump(camera: Camera, *, bytes_n: int = 0, events: int = 0) -> None:
    """Acumula uso en camera.caps['usage'] (persiste con el commit del caller)."""
    caps = dict(camera.caps or {})
    u = dict(caps.get("usage") or {})
    today = datetime.now(UTC).date().isoformat()
    if u.get("day") != today:
        u["day"] = today
        u["bytes_today"] = 0
        u["events_today"] = 0
    u["bytes_today"] = u.get("bytes_today", 0) + bytes_n
    u["events_today"] = u.get("events_today", 0) + events
    u["bytes_total"] = u.get("bytes_total", 0) + bytes_n
    u["events_total"] = u.get("events_total", 0) + events
    caps["usage"] = u
    camera.caps = caps


def usage_out(camera: Camera) -> dict:
    """Shape público del contador + proyección de GB/mes (N2)."""
    u = (camera.caps or {}).get("usage") or {}
    today = datetime.now(UTC).date().isoformat()
    bytes_today = u.get("bytes_today", 0) if u.get("day") == today else 0
    events_today = u.get("events_today", 0) if u.get("day") == today else 0
    return {
        "camera_id": camera.id,
        "name": camera.name,
        "bytes_today": bytes_today,
        "events_today": events_today,
        "bytes_total": u.get("bytes_total", 0),
        "events_total": u.get("events_total", 0),
        # Proyección lineal del día en curso — honesta pero ruidosa en
        # días con pocos eventos; se afina con más historia.
        "gb_month_est": round(bytes_today * 30 / 1e9, 4),
    }
