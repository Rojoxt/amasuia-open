"""Cliente M2M de reniec-gateway (Tectopia): consulta de identidad por
DNI con cache-aside en DynamoDB del lado del gateway. La clave nunca
sale del servidor — el navegador ciudadano llama al endpoint propio
(`/vigilancia/me/dni-lookup/`) y aquí se inyecta X-API-Key.

Contrato: GET {url}/api/v1/dni/{dni} con X-API-Key; responde
nombres/apellidoPaterno/apellidoMaterno (ApisPerú, camelCase) o su
variante snake_case cuando viene del cache."""

import httpx

from app.config import settings
from app.core.tenant_headers import tenant_headers

_TIMEOUT = 10.0


class ReniecGatewayError(Exception):
    pass


class ReniecClient:
    def __init__(self) -> None:
        self.base = (settings.reniec_gateway_url or "").rstrip("/")
        self.api_key = settings.reniec_gateway_api_key or ""

    @property
    def configured(self) -> bool:
        return bool(self.base and self.api_key)

    async def lookup_dni(self, dni: str, user_id: str | None = None) -> dict:
        """Consulta un DNI (8 dígitos). Devuelve normalizado en
        snake_case: nombres, apellido_paterno, apellido_materno. 404 si
        el padrón no lo tiene; ReniecGatewayError ante fallo del
        gateway."""
        if not self.configured:
            raise ReniecGatewayError("reniec-gateway no configurado")
        headers = tenant_headers(api_key=self.api_key, user_id=user_id)
        async with httpx.AsyncClient(timeout=_TIMEOUT) as c:
            resp = await c.get(f"{self.base}/api/v1/dni/{dni}", headers=headers)
        if resp.status_code == 404:
            return {}
        if resp.status_code >= 400:
            raise ReniecGatewayError(f"{resp.status_code}: {resp.text[:200]}")
        data = resp.json() or {}
        payload = data.get("data") if isinstance(data.get("data"), dict) else data
        return {
            "dni": dni,
            "nombres": payload.get("nombres") or "",
            "apellido_paterno": payload.get("apellidoPaterno")
            or payload.get("apellido_paterno")
            or "",
            "apellido_materno": payload.get("apellidoMaterno")
            or payload.get("apellido_materno")
            or "",
        }


def get_reniec_client() -> ReniecClient:
    return ReniecClient()
