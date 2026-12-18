"""Scoping institucional — hace real el "doble opt-in" (N6).

Regla: la AUTORIDAD (scope restringido) solo ve incidentes/cámaras/
evidencia de sitios con `municipal_opt_in` en los distritos que su
JWT declara. La plataforma (admin-key, operadores) ve todo — es el
procesador de datos bajo contrato, no la autoridad.

Antes de este módulo solo `/municipal/feed/` verificaba el
consentimiento; el resto de superficie staff exponía todo el país.
"""

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import StaffScope
from app.domains.vigilancia.models import Camera, Event, Incident, Site


def event_where(scope: StaffScope) -> list:
    """Condiciones WHERE sobre Event (vía site_id del evento)."""
    if scope.districts is None:
        return []
    return [
        Event.site_id.in_(
            select(Site.id).where(
                Site.municipal_opt_in.is_(True),
                Site.district_code.in_(scope.districts),
            )
        )
    ]


def incident_where(scope: StaffScope) -> list:
    """Condiciones WHERE sobre Incident para el scope del actor.

    Lista vacía = sin restricción (plataforma)."""
    if scope.districts is None:
        return []
    return [
        Incident.site_id.in_(select(Site.id).where(Site.municipal_opt_in.is_(True))),
        # district_code denormalizado del incidente (0017); fallback al
        # del sitio para filas históricas sin backfill de distrito.
        Incident.district_code.in_(scope.districts),
    ]


def camera_where(scope: StaffScope) -> list:
    """Condiciones WHERE sobre Camera (join a Site requerido)."""
    if scope.districts is None:
        return []
    return [
        Camera.site_id.in_(select(Site.id).where(Site.municipal_opt_in.is_(True))),
        Camera.site_id.in_(
            select(Site.id).where(Site.district_code.in_(scope.districts))
        ),
    ]


async def incident_in_scope(
    db: AsyncSession, incident_id: int, scope: StaffScope
) -> Incident:
    """Incidente o 404 — la autoridad no puede ni confirmar que existe
    un incidente fuera de su jurisdicción/consentimiento."""
    inc = await db.get(Incident, incident_id)
    if inc is None:
        raise HTTPException(404, "incidente no encontrado")
    if scope.districts is None:
        return inc
    site = await db.get(Site, inc.site_id)
    district = inc.district_code or (site.district_code if site else None)
    if not site or not site.municipal_opt_in or district not in scope.districts:
        raise HTTPException(404, "incidente no encontrado")
    return inc


async def camera_in_scope(
    db: AsyncSession, camera_id: int, scope: StaffScope
) -> Camera:
    cam = await db.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(404, "cámara no encontrada")
    if scope.districts is None:
        return cam
    site = await db.get(Site, cam.site_id)
    if (
        not site
        or not site.municipal_opt_in
        or (site.district_code not in scope.districts)
    ):
        raise HTTPException(404, "cámara no encontrada")
    return cam
