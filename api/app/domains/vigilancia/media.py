"""Media-gateway de evidencia (T35/T38).

- `issue_delivery()` crea un enlace firmado: token opaco aleatorio,
  solo su sha256 vive en la DB. TTL corto (evidence_url_ttl_s).
- `GET /vigilancia/media/{token}` es el único camino de descarga:
  valida expiración/revocación, cuenta la descarga y audita (N7).
- La emisión la hacen endpoints police-only en staff.py — operadores
  sin rol de autoridad ven metadatos, nunca el binario.
"""

import hashlib
import logging
import re
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.storage import get_storage
from app.database import get_db
from app.domains.vigilancia.models import AuditLog, Camera, EvidenceDelivery, Site

log = logging.getLogger(__name__)

router = APIRouter(prefix="/vigilancia/media", tags=["media-gateway"])

# Shape canónico del gateway — único lugar que conoce el path; los
# emisores de enlaces (staff, share) lo importan en vez de armar el
# string a mano (antes existían copias con y sin api_base).
MEDIA_PATH = "/vigilancia/media"


def media_url(token: str) -> str:
    """URL relativa — el SPA le anteponen su VITE_AMASUIA_API_URL."""
    return f"{MEDIA_PATH}/{token}"


def media_url_abs(token: str) -> str:
    """URL absoluta — para enlaces compartidos fuera del SPA
    (WhatsApp, denuncia enviada a terceros)."""
    return f"{settings.public_api_url.rstrip('/')}{media_url(token)}"


async def new_delivery(
    *,
    incident_id: int,
    event_id: int | None,
    kind: str,
    storage_key: str,
    media_type: str,
    issued_by: str,
    folio: str | None = None,
    ttl_s: int | None = None,
) -> tuple[EvidenceDelivery, str]:
    """Crea el registro y devuelve (delivery, token_en_claro).

    T77: al emitir la entrega se aplica S3 Object Lock legal hold al
    binario — la media entregada a la autoridad queda sellada contra
    borrado/reescritura mientras el enlace vive (el hold se libera
    lazy en Storage.delete, cuando la retención legalmente purga tras
    expirar/revocar). `kind='live'` queda fuera: el live-frame no es
    evidencia y su key se sobrescribe cada heartbeat."""
    if kind != "live":
        await get_storage().set_legal_hold(storage_key, True)
    token = secrets.token_urlsafe(32)
    delivery = EvidenceDelivery(
        token_hash=hashlib.sha256(token.encode()).hexdigest(),
        incident_id=incident_id,
        event_id=event_id,
        kind=kind,
        storage_key=storage_key,
        media_type=media_type,
        folio=folio,
        issued_by=issued_by,
        expires_at=datetime.now(UTC)
        + timedelta(seconds=ttl_s or settings.evidence_url_ttl_s),
    )
    return delivery, token


@router.get("/{token}")
async def download_evidence(
    token: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Descarga evidencia por token firmado — audit-on-read (N7)."""
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    delivery = (
        await db.execute(
            select(EvidenceDelivery).where(
                EvidenceDelivery.token_hash == token_hash
            )
        )
    ).scalar_one_or_none()
    if not delivery:
        raise HTTPException(404, "enlace no encontrado")
    if delivery.revoked_at is not None:
        raise HTTPException(403, "enlace revocado")
    now = datetime.now(UTC)
    if delivery.expires_at < now:
        raise HTTPException(410, "enlace expirado")

    if delivery.kind == "live":
        from app.domains.vigilancia.live_stream import require_clear_live_allowed

        match = re.fullmatch(r"live/cam([0-9]{1,19})\.jpg", delivery.storage_key)
        if match is None:
            raise HTTPException(404, "cámara no encontrada")
        cam = await db.get(Camera, int(match.group(1)))
        if cam is None:
            raise HTTPException(404, "cámara no encontrada")
        require_clear_live_allowed(await db.get(Site, cam.site_id))

    data = await get_storage().get(delivery.storage_key)
    if data is None:
        raise HTTPException(404, "binario no disponible")

    delivery.downloads += 1
    delivery.last_download_at = now
    if delivery.first_download_at is None:
        delivery.first_download_at = now
    db.add(
        AuditLog(
            actor_user_id=f"delivery:{delivery.issued_by}",
            action="view_evidence",
            resource=f"evidence_{delivery.kind}",
            resource_id=str(delivery.id),
            ip=request.client.host if request.client else None,
            detail={
                "incident_id": delivery.incident_id,
                "event_id": delivery.event_id,
                "download_n": delivery.downloads,
            },
        )
    )
    await db.commit()
    # Evidencia: nunca cacheable en intermediarios/navegador.
    return Response(
        content=data,
        media_type=delivery.media_type,
        headers={"Cache-Control": "no-store"},
    )
