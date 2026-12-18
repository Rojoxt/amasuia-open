"""Documentos legales versionados (términos, privacidad, cookies, aviso legal).

La plataforma publica un .pdf/.docx/.txt desde la consola admin
(POST /vigilancia/staff/legal/); la landing consume el texto extraído
y el archivo original vía GET /vigilancia/legal/{kind}/ (público,
rate-limit por IP). Historial completo en `legal_documents` — solo
una versión `is_active` por kind.
"""

import logging
import re
import uuid
from pathlib import Path

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Request,
    UploadFile,
)
from fastapi.responses import Response
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import StaffScope, staff_scope
from app.core.legaltext import (
    SUPPORTED_EXTENSIONS,
    content_type_for,
    extension_of,
    extract_text,
)
from app.core.storage import get_storage
from app.database import get_db
from app.domains.vigilancia.models import AuditLog, LegalDocument
from app.domains.vigilancia.staff import _platform_only

log = logging.getLogger(__name__)

staff_router = APIRouter(prefix="/vigilancia/staff/legal", tags=["staff"])
public_router = APIRouter()

LEGAL_KINDS = frozenset({"terms", "privacy", "cookies", "disclaimer"})
DEFAULT_TITLES = {
    "terms": "Términos y Condiciones",
    "privacy": "Política de Privacidad",
    "cookies": "Política de Cookies",
    "disclaimer": "Aviso Legal",
}
MAX_BYTES = 15 * 1024 * 1024  # 15 MB


def _row(d: LegalDocument, *, with_text: bool = False) -> dict:
    out = {
        "id": d.id,
        "kind": d.kind,
        "title": d.title,
        "filename": d.filename,
        "content_type": d.content_type,
        "version": d.version,
        "is_active": d.is_active,
        "uploaded_by": d.uploaded_by,
        "created_at": d.created_at.isoformat() if d.created_at else None,
    }
    if with_text:
        out["content_text"] = d.content_text
        out["download_url"] = f"/vigilancia/legal/{d.kind}/file/"
    return out


def _check_kind(kind: str) -> str:
    kind = kind.strip().lower()
    if kind not in LEGAL_KINDS:
        raise HTTPException(404, "documento legal no encontrado")
    return kind


@staff_router.post("/", status_code=201)
async def publish_legal_document(
    file: UploadFile = File(...),
    kind: str = Form(...),
    title: str | None = Form(None, max_length=200),
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> dict:
    """Publica una versión nueva del documento legal. Solo plataforma.

    Extrae el texto para render nativo en la web, guarda el binario
    original en storage y desactiva la versión anterior (misma
    transacción — el índice parcial único garantiza una activa)."""
    _platform_only(scope)
    kind = kind.strip().lower()
    if kind not in LEGAL_KINDS:
        raise HTTPException(
            422, f"kind inválido — permitidos: {sorted(LEGAL_KINDS)}"
        )
    filename = Path(file.filename or "").name
    ext = extension_of(filename)
    if ext not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            415,
            f"formato no soportado: {ext or 'sin extensión'} "
            f"— aceptados: {sorted(SUPPORTED_EXTENSIONS)}",
        )
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "archivo demasiado grande (máx 15 MB)")
    if not data:
        raise HTTPException(422, "archivo vacío")
    try:
        text = extract_text(filename, data)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    if not text:
        raise HTTPException(422, "no se pudo extraer texto del documento")

    storage = get_storage()
    key = f"legal/{kind}/{uuid.uuid4().hex}.{ext}"
    try:
        await storage.put_at(key, data, content_type=content_type_for(ext))
    except Exception as e:
        log.warning("legal upload a storage falló: %s", e)
        raise HTTPException(503, "storage no disponible") from e

    prev = (
        await db.execute(
            select(LegalDocument).where(
                LegalDocument.kind == kind, LegalDocument.is_active.is_(True)
            )
        )
    ).scalar_one_or_none()
    await db.execute(
        update(LegalDocument)
        .where(LegalDocument.kind == kind, LegalDocument.is_active.is_(True))
        .values(is_active=False)
    )
    row = LegalDocument(
        kind=kind,
        title=(title or "").strip() or DEFAULT_TITLES[kind],
        filename=filename,
        content_type=content_type_for(ext),
        storage_key=key,
        content_text=text,
        version=(prev.version + 1) if prev else 1,
        is_active=True,
        uploaded_by=scope.actor,
    )
    db.add(row)
    db.add(
        AuditLog(
            actor_user_id=scope.actor,
            action="legal_publish",
            resource="legal_documents",
            resource_id=kind,
            detail={"version": row.version, "filename": filename},
        )
    )
    await db.commit()
    return _row(row)


@staff_router.get("/")
async def list_legal_documents(
    kind: str | None = None,
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> list[dict]:
    """Historial de versiones por kind — solo plataforma."""
    _platform_only(scope)
    q = select(LegalDocument).order_by(
        LegalDocument.kind, LegalDocument.version.desc()
    )
    if kind:
        q = q.where(LegalDocument.kind == kind.strip().lower())
    rows = (await db.execute(q)).scalars().all()
    return [_row(d) for d in rows]


async def _active_doc(db: AsyncSession, kind: str) -> LegalDocument:
    doc = (
        await db.execute(
            select(LegalDocument).where(
                LegalDocument.kind == kind, LegalDocument.is_active.is_(True)
            )
        )
    ).scalar_one_or_none()
    if not doc:
        raise HTTPException(404, "documento legal no publicado")
    return doc


@public_router.get("/legal/{kind}/")
async def get_legal_document(
    kind: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Documento legal vigente — público, rate-limit por IP.

    Devuelve el texto extraído para render nativo y `download_url`
    del archivo original."""
    from app.core.ratelimit import allowed

    ip = request.client.host if request.client else "unknown"
    if not await allowed(f"legal:{ip}", limit=30, window_s=60):
        raise HTTPException(429, "demasiadas solicitudes")
    doc = await _active_doc(db, _check_kind(kind))
    return _row(doc, with_text=True)


@public_router.get("/legal/{kind}/file/")
async def get_legal_file(
    kind: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Archivo original del documento vigente — público.

    PDF se sirve inline (visor del navegador); el resto como
    descarga. El filename se sanea a basename ASCII."""
    from app.core.ratelimit import allowed

    ip = request.client.host if request.client else "unknown"
    if not await allowed(f"legalfile:{ip}", limit=30, window_s=60):
        raise HTTPException(429, "demasiadas solicitudes")
    doc = await _active_doc(db, _check_kind(kind))
    data = await get_storage().get(doc.storage_key)
    if data is None:
        raise HTTPException(404, "archivo no disponible")
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", Path(doc.filename).name)
    disposition = (
        "inline"
        if doc.content_type.startswith("application/pdf")
        else "attachment"
    )
    return Response(
        content=data,
        media_type=doc.content_type,
        headers={
            "Content-Disposition": f'{disposition}; filename="{safe_name}"',
            "Cache-Control": "public, max-age=60",
        },
    )
