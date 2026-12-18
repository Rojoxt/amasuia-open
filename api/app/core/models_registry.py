"""Registro de modelos ML firmados (T64).

El manifiesto `models.yaml` vive en el storage de evidencia bajo
`models/` (prod) o en un archivo local (dev/tests). Su firma Ed25519
viaja en el sidecar `models.yaml.sig` y se verifica con
`settings.models_pubkey` — un manifiesto adulterado en S3 no pasa.

Formato del yaml:

    version: "2026.10.21"
    models:
      detect-snapshot:
        file: yolov8m.onnx
        sha256: "<hex del .onnx>"

`ensure_model` descarga el artefacto a `settings.models_dir` solo si
el sha256 local no cuadra — el worker no re-descarga en cada job.
"""

import hashlib
import logging
from pathlib import Path

import yaml

from app.config import settings
from app.core.storage import get_storage
from app.domains.vigilancia.evidence import verify_ed25519

log = logging.getLogger(__name__)

_manifest_cache: tuple[dict, bytes, str | None] | None = None


async def load_manifest(force: bool = False) -> dict | None:
    """Manifiesto verificado (o None si no hay/firma inválida).

    El dict devuelto incluye `signature` y `manifest_raw_b64` — los
    bytes crudos firmados, para que el edge verifique por su cuenta
    antes de bajar artefactos."""
    global _manifest_cache
    if _manifest_cache is not None and not force:
        return _manifest_cache[0]
    raw, sig = await _fetch_manifest()
    if raw is None:
        return None
    if settings.models_pubkey:
        if not sig or not verify_ed25519(settings.models_pubkey, sig, raw):
            log.error("models.yaml: firma Ed25519 inválida — rechazado")
            return None
    else:
        log.warning("models.yaml sin verificar (MODELS_PUBKEY no seteado)")
    manifest = yaml.safe_load(raw) or {}
    manifest["signature"] = sig
    _manifest_cache = (manifest, raw, sig)
    return manifest


async def load_manifest_raw() -> bytes | None:
    """Bytes crudos del manifiesto (lo que está firmado)."""
    if _manifest_cache is None:
        await load_manifest()
    return _manifest_cache[1] if _manifest_cache else None


async def _fetch_manifest() -> tuple[bytes | None, str | None]:
    """Lee el yaml + su firma: archivo local (dev) o storage (prod)."""
    if settings.models_manifest_path:
        path = Path(settings.models_manifest_path)
        if not path.exists():
            return None, None
        sig_path = path.with_name(path.name + ".sig")
        sig = sig_path.read_text().strip() if sig_path.exists() else None
        return path.read_bytes(), sig
    if not settings.s3_endpoint_url:
        return None, None
    storage = get_storage()
    raw = await storage.get(settings.models_manifest_key)
    if raw is None:
        return None, None
    sig_b = await storage.get(settings.models_manifest_key + ".sig")
    return raw, sig_b.decode().strip() if sig_b else None


async def model_info(name: str) -> dict | None:
    m = await load_manifest()
    if not m:
        return None
    info = (m.get("models") or {}).get(name)
    return dict(info, name=name) if info else None


async def model_version(name: str) -> str | None:
    m = await load_manifest()
    if not m or name not in (m.get("models") or {}):
        return None
    return f"{name}@{m.get('version', '?')}"


async def ensure_model(name: str) -> Path:
    """Devuelve el path local del artefacto; lo descarga del storage
    verificando sha256 si el caché no cuadra."""
    info = await model_info(name)
    if not info:
        raise RuntimeError(f"modelo {name!r} ausente del manifiesto")
    expected = (info.get("sha256") or "").lower()
    models_dir = Path(settings.models_dir)
    models_dir.mkdir(parents=True, exist_ok=True)
    dst = models_dir / info["file"]
    if dst.exists() and _sha256_file(dst) == expected:
        return dst
    data = await get_storage().get(f"models/{info['file']}")
    if data is None:
        raise RuntimeError(f"artefacto models/{info['file']} no está en storage")
    if hashlib.sha256(data).hexdigest() != expected:
        raise RuntimeError(f"sha256 de {info['file']} no coincide — descartado")
    tmp = dst.with_suffix(dst.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(dst)
    log.info("modelo %s descargado → %s (%d bytes)", name, dst, len(data))
    return dst


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()
