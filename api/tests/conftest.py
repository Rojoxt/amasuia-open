"""Fixtures pytest — DB de prueba aislada (amasuia_test) + cliente ASGI.

`dev` en docker-compose levanta postgres/redis; conftest crea
`amasuia_test` si no existe, corre migraciones y trunca por test.
"""

import os
from collections.abc import AsyncGenerator
from datetime import UTC, datetime

import asyncpg
import pytest_asyncio

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://amasuia:amasuia@postgres:5432/amasuia_test",
)
MAINTENANCE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql+asyncpg://amasuia:amasuia@postgres:5432/amasuia",
)

os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ.setdefault("ADMIN_API_KEY", "dev-admin-key-amasuia-local-32chars")
os.environ.setdefault("INGEST_API_KEY", "dev-ingest-key-amasuia-local-32ch")


def _pg_dsn(url: str) -> str:
    return url.replace("postgresql+asyncpg://", "postgresql://")


async def _ensure_db_and_migrations() -> None:
    conn = await asyncpg.connect(_pg_dsn(MAINTENANCE_URL))
    try:
        exists = await conn.fetchval(
            "SELECT 1 FROM pg_database WHERE datname='amasuia_test'"
        )
        if not exists:
            await conn.execute("CREATE DATABASE amasuia_test")
    finally:
        await conn.close()

    import asyncio as _asyncio

    from alembic.config import Config

    from alembic import command

    cfg = Config("alembic.ini")
    await _asyncio.to_thread(command.upgrade, cfg, "head")


@pytest_asyncio.fixture()
async def verified_report_phone(db) -> None:
    from app.domains.vigilancia.models import UserProfile, UserVerification

    phone = "+51999880001"
    sub = "citizen-test-1"
    now = datetime.now(UTC)
    db.add(UserProfile(sub=sub, phone=phone, phone_verified_at=now))
    db.add(
        UserVerification(
            user_sub=sub,
            kind="phone",
            status="approved",
            payload={"phone": phone},
            reviewed_at=now,
        )
    )
    await db.commit()


@pytest_asyncio.fixture(scope="session", autouse=True)
async def _db_ready() -> None:
    await _ensure_db_and_migrations()


TRUNCATE_TABLES = [
    "download_flags",
    "legal_documents",
    "public_registration",
    "chat_messages",
    "chat_sessions",
    "commission_entries",
    "installer_sites",
    "installer_profiles",
    "user_verifications",
    "external_inbounds",
    "pending_clips",
    "evidence_request_targets",
    "evidence_requests",
    "evidence_deliveries",
    "contact_requests",
    "audit_log",
    "track_points",
    "tracking_sessions",
    "incident_events",
    "alerts",
    "verify_queue",
    "media_jobs",
    "detections",
    "user_profiles",
    "incidents",
    "incident_stats_hourly",
    "events",
    "chain_anchors",
    "agent_net_samples",
    "e2e_devices",
    "device_tokens",
    "camera_rules",
    "cameras",
    "agents",
    "authorities",
    "municipal_agreements",
    "staff_districts",
    "sites",
]


@pytest_asyncio.fixture()
async def db() -> AsyncGenerator:
    from app.database import SessionLocal

    async with SessionLocal() as session:
        yield session
    async with SessionLocal() as cleanup:
        existing = await cleanup.execute(
            __import__("sqlalchemy").text(
                "SELECT tablename FROM pg_tables WHERE schemaname='public'"
            )
        )
        names = {r[0] for r in existing}
        targets = [t for t in TRUNCATE_TABLES if t in names]
        if targets:
            await cleanup.execute(
                __import__("sqlalchemy").text(
                    f"TRUNCATE {', '.join(targets)} RESTART IDENTITY CASCADE"
                )
            )
            await cleanup.commit()


@pytest_asyncio.fixture(autouse=True)
async def _clean_redis_state():
    from app.core.cache import get_redis

    r = get_redis()
    for pattern in ("amasuia:*", "report:*", "chat:*"):
        async for k in r.scan_iter(pattern):
            await r.delete(k)
    yield


@pytest_asyncio.fixture()
async def client(db) -> AsyncGenerator:
    import httpx

    from app.main import app

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest_asyncio.fixture()
def citizen(client):
    """Override de require_user/require_active_user: ciudadano falso
    sin identity-service."""
    from app.core.auth import require_active_user, require_user
    from app.main import app

    claims = {"sub": "citizen-test-1", "products": ["amasuia"]}
    app.dependency_overrides[require_user] = lambda: claims
    app.dependency_overrides[require_active_user] = lambda: claims
    yield client
    app.dependency_overrides.pop(require_user, None)
    app.dependency_overrides.pop(require_active_user, None)
