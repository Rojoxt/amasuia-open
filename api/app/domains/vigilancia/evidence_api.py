"""Verificación pública de evidencia y anclas del ledger.

Extraído de router.py (split por dominio).
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import (
    require_staff,
    require_user,
)
from app.database import get_db
from app.domains.vigilancia import evidence
from app.domains.vigilancia.helpers import (
    _site_visible_to,
)
from app.domains.vigilancia.models import (
    AccessGrant,
    AuditLog,
    ChainAnchor,
    Event,
    Site,
)
from app.domains.vigilancia.schemas import GrantBatchIn

log = logging.getLogger(__name__)

router = APIRouter()


@router.get("/evidence/verify/{event_id}")
async def evidence_verify(
    event_id: int,
    db: AsyncSession = Depends(get_db),
    _: str = Depends(require_staff),
) -> dict:
    """Verifica la integridad criptográfica de un evento.

    Recalcula todo desde los campos almacenados (no confía en los
    hashes guardados):
    - `content_integrity`: el content-hash recalculado coincide con
      el que el edge afirmó firmar
    - `signature_valid`: firma Ed25519 verificada con la pubkey que
      el agente anuncia por heartbeat
    - `chain_ok`: el eslabón previo y el propio hash-chain cuadran
    - `chain_forward_ok`: el siguiente evento apunta a este — si el
      evento fue insertado/alterado a posteriori se nota aquí
    """
    ev = await db.get(Event, event_id)
    if not ev:
        raise HTTPException(404, "evento no encontrado")
    return await evidence.verify_event(db, ev)


@router.get("/evidence/anchor-pubkey/")
async def evidence_anchor_pubkey() -> dict:
    """Pubkey Ed25519 del servidor de anclaje — pública por diseño:
    cualquiera puede verificar una ancla exportada sin nuestra ayuda."""
    pub = evidence.anchor_pubkey_hex()
    if not pub:
        raise HTTPException(404, "anclaje no configurado")
    return {"pubkey_ed25519": pub, "signer": "amasuia-api anchor"}


@router.get("/evidence/anchors/")
async def evidence_anchors(
    site_id: int,
    limit: int = Query(50, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> list[dict]:
    """Anclas del ledger del sitio — el ciudadano puede exportarlas
    como folio verificable de que la cadena existía en ese instante."""
    site = await db.get(Site, site_id)
    if not site or not await _site_visible_to(db, site, claims):
        raise HTTPException(404, "sitio no encontrado")
    rows = (
        (
            await db.execute(
                select(ChainAnchor)
                .where(ChainAnchor.site_id == site_id)
                .order_by(ChainAnchor.id.desc())
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    # T82: si la publicación S3 está activa, cada ancla tiene una URL
    # pública (prefijo public/ del bucket WORM) — copia fuera del
    # sistema verificable sin sesión ni cooperación del operador.
    from app.config import settings

    external_base = None
    if settings.anchor_publish_s3 and settings.s3_endpoint_url:
        external_base = (
            f"https://{settings.s3_bucket}.s3.{settings.s3_region}"
            f".amazonaws.com/public/anchors/site-{site_id}"
        )
    return [
        {
            "id": a.id,
            "site_id": a.site_id,
            "head_event_id": a.head_event_id,
            "chain_head": a.chain_head,
            "events_count": a.events_count,
            "anchored_at": a.anchored_at.isoformat(),
            "signature": a.signature,
            "external_url": (
                f"{external_base}/{a.anchored_at:%Y%m%dT%H%M%SZ}-{a.id}.json"
                if external_base
                else None
            ),
        }
        for a in rows
    ]


@router.get("/evidence/anchors/{anchor_id}/document/")
async def evidence_anchor_document(
    anchor_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Documento firmado del ancla — público, sin auth.

    Solo contiene hashes y la firma (nada de PII ni topología de
    cámaras): cualquiera que tenga el ID del ancla puede verificar su
    firma Ed25519 contra /evidence/anchor-pubkey/ sin depender del
    bucket S3 ni de una sesión. Además el JSON firmado se publica en
    s3://bucket/public/anchors/ (prefijo de lectura pública) — copia
    externa verificable aunque esta API no responda.

    Rate-limit por IP: el endpoint es anónimo y pega a DB por request;
    60/min es amplio para verificadores reales y corta scraping."""
    from app.core.ratelimit import allowed

    ip = request.client.host if request.client else "unknown"
    if not await allowed(f"amasuia:anchor-doc:{ip}", limit=60, window_s=60):
        raise HTTPException(429, "demasiadas solicitudes — intenta más tarde")
    anchor = await db.get(ChainAnchor, anchor_id)
    if not anchor:
        raise HTTPException(404, "ancla no encontrada")
    return {
        "id": anchor.id,
        "site_id": anchor.site_id,
        "head_event_id": anchor.head_event_id,
        "chain_head": anchor.chain_head,
        "events_count": anchor.events_count,
        "anchored_at": anchor.anchored_at.isoformat(),
        "signature": anchor.signature,
    }


@router.get("/evidence/anchors/{anchor_id}/verify/")
async def evidence_anchor_verify(
    anchor_id: int,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    """Recomputa firma y consistencia del ancla — la verificación no
    confía en lo almacenado."""
    anchor = await db.get(ChainAnchor, anchor_id)
    if not anchor:
        raise HTTPException(404, "ancla no encontrada")
    site = await db.get(Site, anchor.site_id)
    if not site or not await _site_visible_to(db, site, claims):
        raise HTTPException(404, "ancla no encontrada")
    return await evidence.verify_anchor(db, anchor)


# ---- Access grants E2E (T34) ----------------------------------------------
#
# El ciudadano desenvuelve la content-key del evento con su privkey
# (client-side) y la re-envuelve con la pubkey del grantee. La API
# solo guarda blobs envueltos — nunca la content-key en claro.


@router.post("/incidents/{incident_id}/grants/", status_code=201)
async def create_grants(
    incident_id: int,
    body: GrantBatchIn,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    """Otorga acceso E2E a eventos de un incidente propio.

    `items` trae la content-key de cada evento envuelta con la pubkey
    del grantee (producido client-side). Un grant por (evento,sub) —
    re-enviar actualiza el blob (rotación benigna)."""
    from app.domains.vigilancia.models import Incident

    inc = await db.get(Incident, incident_id)
    if not inc:
        raise HTTPException(404, "incidente no encontrado")
    site = await db.get(Site, inc.site_id)
    if not site or site.owner_user_id != str(claims["sub"]):
        raise HTTPException(404, "incidente no encontrado")

    ev_ids = [i.event_id for i in body.items]
    valid = set(
        (
            await db.execute(
                select(Event.id).where(Event.id.in_(ev_ids), Event.site_id == site.id)
            )
        )
        .scalars()
        .all()
    )
    created, skipped = 0, []
    for item in body.items:
        if item.event_id not in valid:
            skipped.append(item.event_id)
            continue
        existing = (
            await db.execute(
                select(AccessGrant).where(
                    AccessGrant.event_id == item.event_id,
                    AccessGrant.grantee_sub == body.grantee_sub,
                )
            )
        ).scalar_one_or_none()
        if existing:
            existing.wrapped_key = item.wrapped_key
            existing.revoked_at = None
        else:
            db.add(
                AccessGrant(
                    incident_id=incident_id,
                    event_id=item.event_id,
                    grantee_sub=body.grantee_sub,
                    wrapped_key=item.wrapped_key,
                    created_by=str(claims["sub"]),
                )
            )
        created += 1
    db.add(
        AuditLog(
            actor_user_id=str(claims["sub"]),
            action="grant",
            resource="incident",
            resource_id=str(incident_id),
            detail={"grantee": body.grantee_sub, "events": created},
        )
    )
    await db.commit()
    return {"granted": created, "skipped_events": skipped}


@router.get("/incidents/{incident_id}/grants/")
async def list_grants(
    incident_id: int,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    """Grants de un incidente.

    - Grantee (sub coincide): devuelve sus `wrapped_key` por evento —
      desenvuelve client-side y descifra la evidencia.
    - Owner del sitio: lista grants con estado (sin el blob — él ya
      puede desenvolver todo con su propia clave)."""
    from app.domains.vigilancia.models import Incident

    inc = await db.get(Incident, incident_id)
    if not inc:
        raise HTTPException(404, "incidente no encontrado")
    site = await db.get(Site, inc.site_id)
    sub = str(claims["sub"])
    is_owner = site and site.owner_user_id == sub

    rows = (
        (
            await db.execute(
                select(AccessGrant).where(
                    AccessGrant.incident_id == incident_id,
                    AccessGrant.revoked_at.is_(None),
                )
            )
        )
        .scalars()
        .all()
    )
    mine = [g for g in rows if g.grantee_sub == sub]
    if not is_owner and not mine:
        raise HTTPException(404, "incidente no encontrado")
    return {
        "mine": [
            {
                "event_id": g.event_id,
                "wrapped_key": g.wrapped_key,
                "created_at": g.created_at.isoformat(),
            }
            for g in mine
        ],
        "all": (
            [
                {
                    "id": g.id,
                    "event_id": g.event_id,
                    "grantee_sub": g.grantee_sub,
                    "created_by": g.created_by,
                    "created_at": g.created_at.isoformat(),
                }
                for g in rows
            ]
            if is_owner
            else None
        ),
    }


@router.delete("/grants/{grant_id}/", status_code=204)
async def revoke_grant(
    grant_id: int,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> None:
    """Revoca un grant — solo el owner del sitio (o quien lo creó)."""
    grant = await db.get(AccessGrant, grant_id)
    if not grant:
        raise HTTPException(404, "grant no encontrado")
    from app.domains.vigilancia.models import Incident

    inc = await db.get(Incident, grant.incident_id)
    site = await db.get(Site, inc.site_id) if inc else None
    sub = str(claims["sub"])
    if not site or (site.owner_user_id != sub and grant.created_by != sub):
        raise HTTPException(404, "grant no encontrado")
    from datetime import UTC, datetime

    grant.revoked_at = datetime.now(UTC)
    db.add(
        AuditLog(
            actor_user_id=sub,
            action="grant_revoke",
            resource="access_grant",
            resource_id=str(grant_id),
        )
    )
    await db.commit()
