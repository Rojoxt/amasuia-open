"""Puntaje antiabuso derivado de revisiones staff de reportes."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import BigInteger, String, and_, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.domains.vigilancia.models import AuditLog, Incident, UserProfile

REPORT_SCORE_WINDOW_DAYS = 30
CONFIRMED_ABUSE_POINTS = 3
REPORT_SUSPENSION_THRESHOLD = 5
REPORT_SUSPENSION_DAYS = 3


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def active_report_suspension(
    profile: UserProfile | None, now: datetime | None = None
) -> datetime | None:
    if profile is None:
        return None
    now = now or datetime.now(UTC)
    until = _aware(profile.reports_suspended_until)
    return until if until and until > now else None


async def latest_window_reviews(
    db: AsyncSession, reporter_sub: str, now: datetime | None = None
):
    """Último veredicto por incidencia, limitado a la ventana móvil."""
    now = now or datetime.now(UTC)
    cutoff = now - timedelta(days=REPORT_SCORE_WINDOW_DAYS)
    challenged = aliased(AuditLog)
    previous_review_id = cast(
        AuditLog.detail["previous_review_id"].as_string(), BigInteger
    )
    latest = (
        select(
            Incident.id.label("incident_id"),
            func.max(AuditLog.id).label("review_id"),
        )
        .join(AuditLog, AuditLog.resource_id == cast(Incident.id, String))
        .where(
            Incident.reporter_sub == reporter_sub,
            Incident.kind == "citizen_report",
            AuditLog.action == "report_review",
            AuditLog.resource == "incident",
        )
        .group_by(Incident.id)
        .subquery()
    )
    rows = (
        await db.execute(
            select(
                latest.c.incident_id,
                AuditLog.id.label("review_id"),
                AuditLog.ts,
                AuditLog.detail,
            )
            .join(AuditLog, AuditLog.id == latest.c.review_id)
            .outerjoin(
                challenged,
                and_(
                    AuditLog.detail["appeal_id"].as_string().is_not(None),
                    AuditLog.detail["verdict"].as_string() == "confirmed_abuse",
                    challenged.id == previous_review_id,
                    challenged.resource_id == AuditLog.resource_id,
                    challenged.action == "report_review",
                ),
            )
            .where(func.coalesce(challenged.ts, AuditLog.ts) >= cutoff)
            .order_by(AuditLog.id)
        )
    ).all()
    return rows


def abuse_rows(rows) -> list:
    return [
        row
        for row in rows
        if (row.detail or {}).get("verdict") == "confirmed_abuse"
    ]


def points_for_rows(rows) -> int:
    return len(abuse_rows(rows)) * CONFIRMED_ABUSE_POINTS


async def report_score(
    db: AsyncSession, reporter_sub: str, now: datetime | None = None
) -> int:
    return points_for_rows(await latest_window_reviews(db, reporter_sub, now))


def _public_row(row) -> dict:
    return {
        "incident_id": row.incident_id,
        "review_id": row.review_id,
        "verdict": (row.detail or {}).get("verdict"),
        "reviewed_at": row.ts.isoformat() if row.ts else None,
    }


def _staff_row(row) -> dict:
    detail = row.detail or {}
    return {
        **_public_row(row),
        "reason": detail.get("reason"),
        "counts_toward_score": detail.get("verdict") == "confirmed_abuse",
    }


async def get_report_standing(
    db: AsyncSession,
    reporter_sub: str,
    *,
    include_details: bool = False,
    now: datetime | None = None,
) -> dict:
    now = now or datetime.now(UTC)
    profile = await db.scalar(
        select(UserProfile).where(UserProfile.sub == reporter_sub)
    )
    rows = await latest_window_reviews(db, reporter_sub, now)
    scoring = abuse_rows(rows)
    until = active_report_suspension(profile, now)
    out = {
        "sub": reporter_sub,
        "window_days": REPORT_SCORE_WINDOW_DAYS,
        "points": points_for_rows(rows),
        "threshold": REPORT_SUSPENSION_THRESHOLD,
        "suspended": until is not None,
        "reports_suspended_until": until.isoformat() if until else None,
        "counted_verdicts": [_public_row(row) for row in scoring],
    }
    if include_details:
        out["incidents"] = [_staff_row(row) for row in rows]
    return out


async def apply_report_suspension(
    db: AsyncSession,
    reporter_sub: str | None,
    before_points: int,
    now: datetime | None = None,
) -> None:
    """Aplica el cruce de umbral o levanta la suspensión al corregir."""
    if not reporter_sub:
        return
    now = now or datetime.now(UTC)
    after_points = await report_score(db, reporter_sub, now)
    profile = await db.scalar(
        select(UserProfile).where(UserProfile.sub == reporter_sub).with_for_update()
    )
    if profile is None:
        return
    if after_points < REPORT_SUSPENSION_THRESHOLD:
        profile.reports_suspended_until = None
    elif before_points < REPORT_SUSPENSION_THRESHOLD:
        profile.reports_suspended_until = now + timedelta(days=REPORT_SUSPENSION_DAYS)
