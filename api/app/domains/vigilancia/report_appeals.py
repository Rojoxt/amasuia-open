"""Apelaciones ciudadanas asociadas a revisiones auditables."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import String, cast, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.domains.vigilancia.models import AuditLog, Incident


class ReportAppealIn(BaseModel):
    review_id: int = Field(gt=0)
    reason: str = Field(min_length=1, max_length=500, pattern=r"\S")


class ReportAppealOut(ReportAppealIn):
    id: int
    status: Literal["pending", "upheld", "corrected", "superseded"]
    created_at: datetime


class ReportAppealEligibility(BaseModel):
    review_id: int | None


class QueuedReportAppeal(ReportAppealOut):
    incident_id: int


def incident_audit(incident_id: int, *actions: str):
    return select(AuditLog).where(
        AuditLog.action.in_(actions),
        AuditLog.resource == "incident",
        AuditLog.resource_id == str(incident_id),
    )


async def latest_report_review(db: AsyncSession, incident_id: int) -> AuditLog | None:
    return await db.scalar(
        incident_audit(incident_id, "report_review")
        .order_by(AuditLog.id.desc())
        .limit(1)
    )


async def appealable_report_review(
    db: AsyncSession, incident_id: int
) -> AuditLog | None:
    review = await latest_report_review(db, incident_id)
    if (
        review
        and review.detail["verdict"] == "confirmed_abuse"
        and "appeal_id" not in review.detail
    ):
        return review
    return None


async def find_report_appeal(
    db: AsyncSession, incident_id: int, review_id: int
) -> AuditLog | None:
    return await db.scalar(
        incident_audit(incident_id, "report_appeal").where(
            AuditLog.detail["review_id"].as_string() == str(review_id)
        )
    )


def appeal_out(appeal: AuditLog, status: str = "pending") -> ReportAppealOut:
    return ReportAppealOut(
        id=appeal.id, created_at=appeal.ts, status=status, **appeal.detail
    )


async def list_report_appeals(
    db: AsyncSession, incident_id: int
) -> list[ReportAppealOut]:
    entries = (
        await db.scalars(
            incident_audit(incident_id, "report_review", "report_appeal").order_by(
                AuditLog.id.desc()
            )
        )
    ).all()
    reviews = [entry for entry in entries if entry.action == "report_review"]
    latest = reviews[0] if reviews else None
    resolutions = {
        review.detail["appeal_id"]: review.detail["verdict"]
        for review in reviews
        if "appeal_id" in review.detail
    }
    results = []
    for appeal in (entry for entry in entries if entry.action == "report_appeal"):
        if appeal.id in resolutions:
            status = (
                "upheld" if resolutions[appeal.id] == "confirmed_abuse" else "corrected"
            )
        elif latest and appeal.detail["review_id"] == latest.id:
            status = "pending"
        else:
            status = "superseded"
        results.append(appeal_out(appeal, status))
    return results


async def pending_report_appeals(
    db: AsyncSession, limit: int, after_id: int
) -> list[QueuedReportAppeal]:
    review = aliased(AuditLog)
    latest_review_id = (
        select(review.id)
        .where(
            review.action == "report_review",
            review.resource == "incident",
            review.resource_id == AuditLog.resource_id,
        )
        .order_by(review.id.desc())
        .limit(1)
        .correlate(AuditLog)
        .scalar_subquery()
    )
    rows = await db.execute(
        select(AuditLog, Incident.id)
        .join(Incident, cast(Incident.id, String) == AuditLog.resource_id)
        .where(
            Incident.kind == "citizen_report",
            AuditLog.action == "report_appeal",
            AuditLog.resource == "incident",
            AuditLog.id > after_id,
            AuditLog.detail["review_id"].as_string() == cast(latest_review_id, String),
        )
        .order_by(AuditLog.id)
        .limit(limit)
    )
    return [
        QueuedReportAppeal(incident_id=incident_id, **appeal_out(appeal).model_dump())
        for appeal, incident_id in rows
    ]
