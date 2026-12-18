"""Cliente M2M de referrals-service (Tectopia, R44).

Auth: `X-App-Slug: amasuia` + `X-API-Key` + tenant context canónico
ADR-0004. Fail-soft: sin URL/key el servicio se reporta deshabilitado
y los endpoints ciudadano devuelven `enabled:false` — la app nunca
guarda estado de referidos (regla 3 del servicio)."""

import uuid

import httpx

from app.config import settings
from app.core.tenant_headers import tenant_headers

_TIMEOUT = 8.0


class ReferralsError(Exception):
    pass


class ReferralsClient:
    def __init__(self) -> None:
        self.base = (settings.referrals_service_url or "").rstrip("/")
        self.enabled = bool(self.base and settings.referrals_api_key)

    async def _req(
        self, method: str, path: str, payload: dict | None = None
    ) -> dict | list | None:
        if not self.enabled:
            return None
        headers = tenant_headers(
            api_key=settings.referrals_api_key or "",
            extra={"X-App-Slug": "amasuia"},
        )
        async with httpx.AsyncClient(timeout=_TIMEOUT) as c:
            resp = await c.request(
                method, f"{self.base}{path}", json=payload, headers=headers
            )
        if resp.status_code == 404:
            return {"status": "not_found"}
        if resp.status_code >= 400:
            raise ReferralsError(f"{resp.status_code}: {resp.text[:200]}")
        return resp.json() if resp.content else {}

    async def get_or_create_code(
        self, subject_ref: str, contact_hint: str | None = None
    ) -> dict | None:
        # El servicio resuelve el subject_ref del path: UUID → user_id,
        # resto → external_ref. El body debe usar el MISMO namespace o
        # el código queda bajo external_ref y invites/rewards (que
        # resuelven UUID→referrer_id) no lo encuentran.
        body: dict = {"type": "user"}
        try:
            uuid.UUID(subject_ref)
            body["user_id"] = subject_ref
        except (ValueError, AttributeError):
            body["external_ref"] = subject_ref
        if contact_hint:
            body["contact_hint"] = contact_hint[:200]
        return await self._req("POST", f"/api/v1/subjects/{subject_ref}/codes", body)

    async def subject_referrals(self, subject_ref: str) -> dict | list | None:
        return await self._req(
            "GET", f"/api/v1/subjects/{subject_ref}/referrals?limit=50"
        )

    async def subject_rewards(self, subject_ref: str) -> dict | list | None:
        return await self._req(
            "GET", f"/api/v1/subjects/{subject_ref}/rewards?limit=50"
        )

    async def create_invites(
        self, subject_ref: str, channel: str, contacts: list[str]
    ) -> dict | list | None:
        return await self._req(
            "POST",
            f"/api/v1/subjects/{subject_ref}/invites",
            {"channel": channel, "contacts": contacts[:20]},
        )


_client: ReferralsClient | None = None


def get_referrals_client() -> ReferralsClient:
    global _client
    if _client is None:
        _client = ReferralsClient()
    return _client
