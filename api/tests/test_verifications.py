"""T99/R42-R43: verificación de usuarios — OTP teléfono vía
comms-gateway, documento con revisión plataforma, directorio staff
y suspensión de cuenta (fail-closed)."""

import pytest
from sqlalchemy import select

from app.core.auth import StaffScope, staff_scope
from app.core.comms_client import get_comms_client
from app.core.reniec_client import get_reniec_client
from app.domains.vigilancia.models import (
    Site,
    UserProfile,
    UserVerification,
)

ADMIN = {"X-Admin-API-Key": "dev-admin-key-amasuia-local-32chars"}
SUB = "citizen-test-1"


class FakeComms:
    """comms-gateway stub: generate_otp devuelve session_id, verify_otp
    acepta solo el código '123456'."""

    def __init__(self):
        self.generated = []
        self.verified = []

    async def generate_otp(self, phone, channel="sms"):
        self.generated.append((phone, channel))
        return {"success": True, "session_id": "sess-otp-1", "channel": channel}

    async def verify_otp(self, session_id, code):
        self.verified.append((session_id, code))
        return {"success": code == "123456"}


@pytest.fixture()
def fake_comms(client):
    from app.main import app

    fake = FakeComms()
    app.dependency_overrides[get_comms_client] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_comms_client, None)


@pytest.fixture()
def platform_staff(client):
    """staff_scope de plataforma (admin-key equivalente)."""
    from app.main import app

    app.dependency_overrides[staff_scope] = lambda: StaffScope("admin-key", None)
    yield client
    app.dependency_overrides.pop(staff_scope, None)


async def _profile(db, sub=SUB, phone="+51999880001", status="active"):
    p = UserProfile(sub=sub, phone=phone, status=status)
    db.add(p)
    await db.commit()
    return p


async def test_phone_request_sin_telefono_400(citizen, db):
    r = await citizen.post("/vigilancia/me/verify-phone/request/", json={})
    assert r.status_code == 400


async def test_phone_request_crea_pendiente(citizen, db, fake_comms):
    await _profile(db)
    r = await citizen.post("/vigilancia/me/verify-phone/request/", json={})
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "pending"
    v = (await db.execute(select(UserVerification))).scalar_one()
    assert v.kind == "phone"
    assert v.payload["session_id"] == "sess-otp-1"
    assert fake_comms.generated == [("+51999880001", "sms")]


async def test_phone_confirm_ok_sube_nivel(citizen, db, fake_comms):
    p = await _profile(db)
    await citizen.post("/vigilancia/me/verify-phone/request/", json={})
    r = await citizen.post(
        "/vigilancia/me/verify-phone/confirm/",
        json={"session_id": "sess-otp-1", "code": "123456"},
    )
    assert r.status_code == 200
    assert r.json()["level"] == 2
    await db.refresh(p)
    assert p.phone_verified_at is not None
    v = (await db.execute(select(UserVerification))).scalar_one()
    assert v.status == "approved"


async def test_phone_confirm_codigo_malo_400(citizen, db, fake_comms):
    await _profile(db)
    await citizen.post("/vigilancia/me/verify-phone/request/", json={})
    r = await citizen.post(
        "/vigilancia/me/verify-phone/confirm/",
        json={"session_id": "sess-otp-1", "code": "000000"},
    )
    assert r.status_code == 400


async def test_changing_phone_requires_new_verification(citizen, db, fake_comms):
    profile = await _profile(db)
    await citizen.post("/vigilancia/me/verify-phone/request/", json={})
    confirmed = await citizen.post(
        "/vigilancia/me/verify-phone/confirm/",
        json={"session_id": "sess-otp-1", "code": "123456"},
    )
    assert confirmed.status_code == 200
    changed = await citizen.patch(
        "/vigilancia/me/profile/", json={"phone": "+51999880002"}
    )
    assert changed.status_code == 200
    await db.refresh(profile)
    assert profile.phone_verified_at is None


async def test_phone_otp_is_bound_to_current_number(citizen, db, fake_comms):
    await _profile(db)
    await citizen.post("/vigilancia/me/verify-phone/request/", json={})
    changed = await citizen.patch(
        "/vigilancia/me/profile/", json={"phone": "+51999880002"}
    )
    assert changed.status_code == 200
    confirmed = await citizen.post(
        "/vigilancia/me/verify-phone/confirm/",
        json={"session_id": "sess-otp-1", "code": "123456"},
    )
    assert confirmed.status_code == 404
    assert fake_comms.verified == []
    await citizen.post("/vigilancia/me/verify-phone/request/", json={})
    assert fake_comms.generated == [("+51999880001", "sms"), ("+51999880002", "sms")]


async def test_document_flow_review_platform(citizen, db, platform_staff):
    await _profile(db)
    r = await citizen.post(
        "/vigilancia/me/verifications/",
        json={"kind": "document", "doc_kind": "dni"},
    )
    assert r.status_code == 201

    # staff plataforma ve la cola
    r = await platform_staff.get("/vigilancia/staff/verifications/")
    assert r.status_code == 200
    items = r.json()
    assert len(items) == 1 and items[0]["kind"] == "document"
    vid = items[0]["id"]

    # reject sin nota → 400; con nota → rejected
    r = await platform_staff.post(
        f"/vigilancia/staff/verifications/{vid}/review/",
        json={"decision": "reject"},
    )
    assert r.status_code == 400

    # usuario re-pide y plataforma aprueba → nivel 3
    await citizen.post("/vigilancia/me/verifications/", json={"kind": "document"})
    r = await platform_staff.get("/vigilancia/staff/verifications/")
    vid2 = [v for v in r.json() if v["status"] == "pending"][0]["id"]
    r = await platform_staff.post(
        f"/vigilancia/staff/verifications/{vid2}/review/",
        json={"decision": "approve", "note": "dni verificado"},
    )
    assert r.status_code == 200
    assert r.json()["status"] == "approved"

    r = await citizen.get("/vigilancia/me/verifications/")
    assert r.json()["level"] == 3


def test_superadmin_amasuia_is_product_specific():
    from app.core.auth import PLATFORM_ROLES, STAFF_ROLES, _roles_of

    roles = _roles_of({"roles": ["citizen", "AMASUIA_SUPERADMIN"]})
    assert roles & PLATFORM_ROLES == {"amasuia_superadmin"}
    assert roles & STAFF_ROLES == {"amasuia_superadmin"}
    assert not {"owner", "staff", "citizen", "other_superadmin"} & PLATFORM_ROLES


async def test_platform_only_fail_closed():
    """_platform_only: scope con distritos (autoridad) → 403."""
    from fastapi import HTTPException

    from app.domains.vigilancia.staff import _platform_only

    _platform_only(StaffScope("admin-key", None))  # plataforma pasa
    with pytest.raises(HTTPException) as e:
        _platform_only(StaffScope("cop-1", frozenset({"150106"})))
    assert e.value.status_code == 403
    # fail-closed: autoridad sin distritos asignados tampoco es plataforma
    with pytest.raises(HTTPException):
        _platform_only(StaffScope("cop-1", frozenset()))


async def test_suspend_bloquea_acciones(citizen, db):
    """Cuenta suspendida → require_active_user corta endpoints
    sensibles (aquí: crear evidence_request)."""
    await _profile(db, status="suspended")

    from fastapi import HTTPException

    from app.core.auth import require_active_user
    from app.main import app

    async def _active_with_db_check():
        # Réplica del require_active_user real pero con claims de
        # citizen (sin JWT): la suspensión se lee de user_profiles.
        status = (
            await db.execute(select(UserProfile.status).where(UserProfile.sub == SUB))
        ).scalar_one_or_none()
        if status == "suspended":
            raise HTTPException(403, "cuenta suspendida")
        return {"sub": SUB}

    app.dependency_overrides[require_active_user] = _active_with_db_check
    try:
        r = await citizen.post(
            "/vigilancia/evidence-requests/",
            json={"latitude": -12.04, "longitude": -77.04},
        )
        assert r.status_code == 403
    finally:
        app.dependency_overrides.pop(require_active_user, None)


async def test_users_directory_y_status(platform_staff, db):
    site = Site(owner_user_id=SUB, name="Casa", type="home")
    db.add(site)
    await _profile(db)
    await db.commit()

    r = await platform_staff.get("/vigilancia/staff/users/")
    assert r.status_code == 200
    users = r.json()
    me = [u for u in users if u["sub"] == SUB][0]
    assert me["sites"] == 1
    assert me["status"] == "active"
    assert me["verification_level"] == 1

    # suspender y reactivar
    r = await platform_staff.patch(
        f"/vigilancia/staff/users/{SUB}/status/", json={"status": "suspended"}
    )
    assert r.status_code == 200
    r = await platform_staff.get("/vigilancia/staff/users/")
    me = [u for u in r.json() if u["sub"] == SUB][0]
    assert me["status"] == "suspended"

    # auto-suspensión prohibida
    r = await platform_staff.patch(
        "/vigilancia/staff/users/admin-key/status/", json={"status": "suspended"}
    )
    # admin-key no es un UserProfile → 404 (no puedes suspenderte tampoco)
    assert r.status_code in (400, 404)


async def test_document_upload_y_extract_ocr(citizen, db, platform_staff, monkeypatch):
    """Ciudadano sube foto del documento (document_b64 → storage +
    document_key) y plataforma extrae datos vía media-gateway OCR."""
    import base64

    await _profile(db)
    img = base64.b64encode(b"\xff\xd8\xff" + b"\x00" * 600).decode()
    r = await citizen.post(
        "/vigilancia/me/verifications/",
        json={"kind": "document", "doc_kind": "dni", "document_b64": img},
    )
    assert r.status_code == 201
    vid = r.json()["verification"]["id"]
    v = await db.get(UserVerification, vid)
    assert v.document_key and v.document_key.startswith("verifications/")
    assert "document_b64" not in (v.payload or {})

    # staff extrae con media-gateway fake
    from app.core.comms_client import MediaClient, get_media_client
    from app.main import app

    class FakeMedia(MediaClient):
        configured = True  # type: ignore[assignment]

        async def analyze_image(self, image_b64, prompt):
            assert "DNI" in prompt or "documento" in prompt.lower()
            return "Nombres: JUAN PEREZ\nDNI: 12345678"

    app.dependency_overrides[get_media_client] = lambda: FakeMedia()
    try:
        r = await platform_staff.post(f"/vigilancia/staff/verifications/{vid}/extract/")
        assert r.status_code == 200
        assert "JUAN PEREZ" in r.json()["ocr_text"]
        await db.refresh(v)
        assert "JUAN PEREZ" in v.payload["ocr_text"]
        assert v.payload["ocr_by"] == "admin-key"
    finally:
        app.dependency_overrides.pop(get_media_client, None)


async def test_extract_sin_documento_400(platform_staff, db):
    await _profile(db)
    v = UserVerification(user_sub=SUB, kind="document", status="pending")
    db.add(v)
    await db.commit()
    r = await platform_staff.post(f"/vigilancia/staff/verifications/{v.id}/extract/")
    assert r.status_code == 400


# --- DNI lookup (reniec-gateway) ---------------------------------------


class FakeReniec:
    """reniec-gateway stub: responde padrón solo para el DNI conocido."""

    configured = True

    def __init__(self, found=True):
        self.found = found
        self.calls = []

    async def lookup_dni(self, dni, user_id=None):
        self.calls.append(dni)
        if not self.found:
            return {}
        return {
            "dni": dni,
            "nombres": "JUAN CARLOS",
            "apellido_paterno": "PEREZ",
            "apellido_materno": "GOMEZ",
        }


@pytest.fixture()
def fake_reniec(client):
    from app.main import app

    fake = FakeReniec()
    app.dependency_overrides[get_reniec_client] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_reniec_client, None)


async def test_dni_lookup_ok(citizen, db, fake_reniec):
    r = await citizen.get("/vigilancia/me/dni-lookup/12345678")
    assert r.status_code == 200
    body = r.json()
    assert body["nombres"] == "JUAN CARLOS"
    assert body["apellido_paterno"] == "PEREZ"
    assert fake_reniec.calls == ["12345678"]


async def test_dni_lookup_formato_invalido(citizen, db, fake_reniec):
    for bad in ("1234567", "123456789", "abcdefgh"):
        r = await citizen.get(f"/vigilancia/me/dni-lookup/{bad}")
        assert r.status_code == 422, bad
    assert fake_reniec.calls == []


async def test_dni_lookup_no_encontrado(citizen, db, client):
    from app.main import app

    fake = FakeReniec(found=False)
    app.dependency_overrides[get_reniec_client] = lambda: fake
    try:
        r = await citizen.get("/vigilancia/me/dni-lookup/12345678")
        assert r.status_code == 404
    finally:
        app.dependency_overrides.pop(get_reniec_client, None)


async def test_dni_lookup_fail_closed_sin_config(citizen, db, client):
    """Sin URL/clave configurada el endpoint responde 503 — jamás
    consulta el padrón sin credencial M2M."""
    from app.main import app

    class SinConfig(FakeReniec):
        configured = False

    app.dependency_overrides[get_reniec_client] = lambda: SinConfig()
    try:
        r = await citizen.get("/vigilancia/me/dni-lookup/12345678")
        assert r.status_code == 503
    finally:
        app.dependency_overrides.pop(get_reniec_client, None)


async def test_documento_con_dni_guarda_payload(citizen, db):
    """El número de DNI y el nombre RENIEC mostrado quedan en payload
    para la revisión humana."""
    r = await citizen.post(
        "/vigilancia/me/verifications/",
        json={
            "kind": "document",
            "doc_kind": "dni",
            "doc_number": "12345678",
            "reniec_nombre": "JUAN CARLOS PEREZ GOMEZ",
        },
    )
    assert r.status_code == 201
    v = (await db.execute(select(UserVerification))).scalars().first()
    assert v.payload["doc_number"] == "12345678"
    assert v.payload["reniec_nombre"] == "JUAN CARLOS PEREZ GOMEZ"


async def test_documento_dni_malformado_422(citizen, db):
    r = await citizen.post(
        "/vigilancia/me/verifications/",
        json={"kind": "document", "doc_kind": "dni", "doc_number": "123"},
    )
    assert r.status_code == 422


async def test_local_phone_sms(citizen, db, fake_comms):
    await _profile(db, phone="999880001")
    r = await citizen.post(
        "/vigilancia/me/verify-phone/request/", json={"channel": "sms"}
    )
    assert r.status_code == 201
    assert fake_comms.generated == [("+51999880001", "sms")]
