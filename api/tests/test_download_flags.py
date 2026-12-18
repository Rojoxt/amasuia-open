"""Flags de visibilidad de /descargar — toggle admin + lectura pública."""

ADMIN = {"X-Admin-API-Key": "dev-admin-key-amasuia-local-32chars"}


async def test_default_all_visible(client, db):
    r = await client.get("/vigilancia/downloads/")
    assert r.status_code == 200
    assert r.json()["flags"] == {"edge_pc": True, "apk": True}


async def test_patch_hides_and_public_reflects(client, db):
    r = await client.patch(
        "/vigilancia/staff/downloads/", json={"apk": False}, headers=ADMIN
    )
    assert r.status_code == 200, r.text
    assert r.json()["flags"] == {"edge_pc": True, "apk": False}

    pub = await client.get("/vigilancia/downloads/")
    assert pub.json()["flags"]["apk"] is False
    assert pub.json()["flags"]["edge_pc"] is True


async def test_patch_reenables(client, db):
    await client.patch(
        "/vigilancia/staff/downloads/", json={"edge_pc": False}, headers=ADMIN
    )
    r = await client.patch(
        "/vigilancia/staff/downloads/", json={"edge_pc": True}, headers=ADMIN
    )
    assert r.json()["flags"]["edge_pc"] is True


async def test_patch_requires_auth(client, db):
    r = await client.patch("/vigilancia/staff/downloads/", json={"apk": False})
    assert r.status_code in (401, 403)
    r = await client.get("/vigilancia/staff/downloads/")
    assert r.status_code in (401, 403)


async def test_patch_empty_body_422(client, db):
    r = await client.patch("/vigilancia/staff/downloads/", json={}, headers=ADMIN)
    assert r.status_code == 422


async def test_staff_get_includes_meta(client, db):
    await client.patch(
        "/vigilancia/staff/downloads/", json={"apk": False}, headers=ADMIN
    )
    r = await client.get("/vigilancia/staff/downloads/", headers=ADMIN)
    assert r.status_code == 200
    body = r.json()
    assert body["flags"]["apk"] is False
    assert body["meta"]["apk"]["updated_by"] == "admin-key"
    assert "edge_pc" not in body["meta"]  # nunca se tocó


async def test_toggle_audited(client, db):
    from sqlalchemy import select

    from app.domains.vigilancia.models import AuditLog

    await client.patch(
        "/vigilancia/staff/downloads/", json={"apk": False}, headers=ADMIN
    )
    rows = (
        (
            await db.execute(
                select(AuditLog).where(AuditLog.action == "downloads_toggle")
            )
        )
        .scalars()
        .all()
    )
    assert len(rows) == 1
    assert rows[0].detail == {"apk": False}
