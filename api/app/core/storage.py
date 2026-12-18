"""Storage de evidencia: snapshots/clips (S3-compatible o disco local en dev)."""

import asyncio
import base64
import logging
import uuid
from pathlib import Path

from app.config import settings

log = logging.getLogger(__name__)

# Tri-estado module-level: None = sin probar, True/False = el bucket
# soporta/no soporta Object Lock. get_storage() crea Storage nuevo por
# llamada — el descubrimiento debe sobrevivir a la instancia.
_OBJECT_LOCK_OK: bool | None = None

# Cliente boto3 compartido — crear uno por llamada repetía el
# handshake TLS y la resolución de credenciales en cada objeto.
_S3_CLIENT = None


def _s3():
    """Cliente boto3 singleton (thread-safe: boto3 lo es por diseño)."""
    global _S3_CLIENT
    if _S3_CLIENT is None:
        import boto3

        _S3_CLIENT = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
            region_name=settings.s3_region,
        )
    return _S3_CLIENT


class Storage:
    """Escribe binarios y devuelve `key` tipo `snapshots/<uuid>.jpg`."""

    def __init__(self) -> None:
        self.local_dir = Path(settings.evidence_storage_dir)

    async def put(self, prefix: str, data: bytes, ext: str) -> str:
        key = f"{prefix}/{uuid.uuid4().hex}.{ext}"
        if settings.s3_endpoint_url:
            return await self._put_s3(key, data)
        path = self.local_dir / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return key

    async def _put_s3(self, key: str, data: bytes) -> str:
        # boto3 es síncrono: sin to_thread cada upload bloquea el
        # event loop del API completo durante el roundtrip.
        await asyncio.to_thread(
            _s3().put_object, Bucket=settings.s3_bucket, Key=key, Body=data
        )
        return key

    async def put_at(
        self, key: str, data: bytes, content_type: str | None = None
    ) -> str:
        """Escribe en una key fija (overwrite) — live-frames, thumbs.

        La key la construye el servidor; se valida contra traversal
        igual que en lectura."""
        if settings.s3_endpoint_url:
            kwargs = {"Bucket": settings.s3_bucket, "Key": key, "Body": data}
            if content_type:
                kwargs["ContentType"] = content_type
            await asyncio.to_thread(_s3().put_object, **kwargs)
            return key
        path = self.local_path(key)  # valida traversal
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return key

    async def get(self, key: str) -> bytes | None:
        """Lee un binario por key — S3 con fallback a disco local.

        Las keys son agnósticas al backend (`prefix/<uuid>.<ext>`) pero
        los objetos viven donde `put` los escribió en su momento: si la
        instancia corrió con disco local antes de activarse S3 (o un
        objeto nunca se migró), leer solo S3 declara faltante evidencia
        que sí existe — el sweep T63 lo reporta como pérdida falsa."""
        if settings.s3_endpoint_url:
            data = await self._get_s3(key)
            if data is not None:
                return data
        path = self.local_path(key)
        return path.read_bytes() if path.exists() else None

    async def _get_s3(self, key: str) -> bytes | None:
        s3 = _s3()

        def _fetch() -> bytes | None:
            try:
                obj = s3.get_object(Bucket=settings.s3_bucket, Key=key)
                return obj["Body"].read()
            except s3.exceptions.NoSuchKey:
                return None

        return await asyncio.to_thread(_fetch)

    async def delete(self, key: str) -> None:
        """Borra un binario — usado por la retención por plan.
        Idempotente: una key ausente no es error.

        Si el objeto está bajo legal hold (entregado a la autoridad y
        luego el enlace expiró/revocado), la app ya decidió borrarlo —
        el hold se levanta y se reintenta una vez. El hold nunca bloquea
        la retención ARCO: su rol es impedir el borrado *accidental*
        mientras la entrega está vigente, no retener para siempre."""
        if settings.s3_endpoint_url:
            s3 = _s3()

            def _delete() -> None:
                from botocore.exceptions import ClientError

                try:
                    s3.delete_object(Bucket=settings.s3_bucket, Key=key)
                except ClientError as e:
                    code = e.response.get("Error", {}).get("Code", "")
                    if code not in ("AccessDenied", "NoSuchKey"):
                        raise
                    if code == "NoSuchKey":
                        return
                    self._release_hold(s3, key)
                    s3.delete_object(Bucket=settings.s3_bucket, Key=key)

            await asyncio.to_thread(_delete)
            return
        self.local_path(key).unlink(missing_ok=True)

    async def set_legal_hold(self, key: str, hold: bool) -> bool:
        """Sella/des-sella un objeto con S3 Object Lock legal hold (T77).

        Se llama al emitir una EvidenceDelivery: la media entregada a
        la autoridad no puede ser borrada ni reescrita mientras el
        enlace vive. Devuelve False si el backend no soporta Object
        Lock (disco local / bucket sin la feature) — best-effort,
        nunca bloquea la emisión del enlace."""
        global _OBJECT_LOCK_OK
        if not settings.s3_endpoint_url or _OBJECT_LOCK_OK is False:
            return False
        s3 = _s3()

        def _hold() -> tuple[bool, str]:
            from botocore.exceptions import ClientError

            try:
                s3.put_object_legal_hold(
                    Bucket=settings.s3_bucket,
                    Key=key,
                    ObjectLockLegalHold={"Status": "ON" if hold else "OFF"},
                )
                return True, ""
            except ClientError as e:
                code = e.response.get("Error", {}).get("Code", "")
                return False, code

        ok, code = await asyncio.to_thread(_hold)
        if ok:
            _OBJECT_LOCK_OK = True
            return True
        if code in ("InvalidRequest", "NotImplemented", "NoSuchKey"):
            # Bucket sin Object Lock (o key ausente): no reintentar.
            _OBJECT_LOCK_OK = False
        log.warning("legal hold %s sobre %s falló: %s", hold, key, code)
        return False

    def _release_hold(self, s3, key: str) -> None:
        try:
            s3.put_object_legal_hold(
                Bucket=settings.s3_bucket,
                Key=key,
                ObjectLockLegalHold={"Status": "OFF"},
            )
        except Exception as e:
            log.warning("release legal hold %s falló: %s", key, e)

    def local_path(self, key: str) -> Path:
        """Resuelve `key` dentro de local_dir — rechaza traversal.

        Las keys las genera el servidor (`prefix/<uuid>.<ext>`), pero la
        validación es barata y evita servir archivos arbitrarios si una
        fila se manipula."""
        path = (self.local_dir / key).resolve()
        if self.local_dir.resolve() not in path.parents:
            raise ValueError(f"storage key inválida: {key!r}")
        return path


def decode_b64(data_b64: str) -> bytes:
    return base64.b64decode(data_b64)


def get_storage() -> Storage:
    return Storage()
