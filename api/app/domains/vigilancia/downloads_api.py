"""Flags de visibilidad de los binarios de /descargar.

La plataforma enciende/apaga cada artefacto (edge_pc, apk) desde la
consola admin; la landing lee el mapa público y oculta la card
correspondiente. Sin fila en BD = visible (comportamiento histórico
— la página siempre mostró ambos).
"""

import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import StaffScope, staff_scope
from app.database import get_db
from app.domains.vigilancia.models import AuditLog, DownloadFlag
from app.domains.vigilancia.staff import _platform_only

log = logging.getLogger(__name__)

staff_router = APIRouter(prefix="/vigilancia/staff/downloads", tags=["staff"])
public_router = APIRouter()

DOWNLOAD_KINDS = ("edge_pc", "apk")


async def _flags_map(db: AsyncSession) -> dict[str, bool]:
    rows = (await db.execute(select(DownloadFlag))).scalars().all()
    flags = {r.kind: r.enabled for r in rows}
    return {k: flags.get(k, True) for k in DOWNLOAD_KINDS}


class DownloadFlagsIn(BaseModel):
    edge_pc: bool | None = None
    apk: bool | None = None


@staff_router.get("/")
async def list_download_flags(
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> dict:
    """Estado actual + quién lo tocó por última vez — solo plataforma."""
    _platform_only(scope)
    rows = (
        (await db.execute(select(DownloadFlag).order_by(DownloadFlag.kind)))
        .scalars()
        .all()
    )
    by_kind = {r.kind: r for r in rows}
    return {
        "flags": await _flags_map(db),
        "meta": {
            k: {
                "updated_by": r.updated_by,
                "updated_at": r.updated_at.isoformat() if r.updated_at else None,
            }
            for k, r in by_kind.items()
        },
    }


@staff_router.patch("/")
async def set_download_flags(
    body: DownloadFlagsIn,
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> dict:
    """Activa/desactiva binarios. Solo plataforma; auditado."""
    _platform_only(scope)
    changes = {
        k: v
        for k, v in body.model_dump(exclude_none=True).items()
        if k in DOWNLOAD_KINDS
    }
    if not changes:
        raise HTTPException(422, "nada que cambiar — flags: edge_pc, apk")
    now = datetime.now(UTC)
    for kind, enabled in changes.items():
        row = await db.get(DownloadFlag, kind)
        if row is None:
            row = DownloadFlag(kind=kind, enabled=enabled)
            db.add(row)
        row.enabled = enabled
        row.updated_by = scope.actor
        row.updated_at = now
    db.add(
        AuditLog(
            actor_user_id=scope.actor,
            action="downloads_toggle",
            resource="download_flags",
            detail=changes,
        )
    )
    await db.commit()
    return {"flags": await _flags_map(db)}


@public_router.get("/downloads/")
async def public_download_flags(
    request: Request, db: AsyncSession = Depends(get_db)
) -> dict:
    """Mapa público de visibilidad — rate-limit por IP, cero auth.

    La landing lo consulta al montar /descargar; sin fila = visible."""
    from app.core.ratelimit import allowed

    ip = request.client.host if request.client else "unknown"
    if not await allowed(f"dlflags:{ip}", limit=60, window_s=60):
        raise HTTPException(429, "demasiadas solicitudes")
    return {"flags": await _flags_map(db)}
