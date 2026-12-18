import base64
import json

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.config import settings
from app.core.auth import require_user
from app.domains.vigilancia.models import Agent, Site
from app.main import app
from tests.test_vigilancia import _site_and_camera

pytestmark = pytest.mark.asyncio


def _manifest(signer, site_id, revision):
    payload = json.dumps(
        {
            "type": "amasuia-evidence-recipients-v1",
            "site_id": site_id,
            "revision": revision,
            "citizen": "ab" * 32,
            "devices": [],
        }
    ).encode()
    return {
        "authority": signer.public_key().public_bytes_raw().hex(),
        "payload": base64.b64encode(payload).decode(),
        "signature": signer.sign(payload).hex(),
    }


async def test_signed_policy_transport_is_bound_to_site(citizen, db, monkeypatch):
    _, agent_id, edge_headers = await _site_and_camera(citizen)
    agent = await db.get(Agent, agent_id)
    site = await db.get(Site, agent.site_id)
    site.evidence_pubkey = "ab" * 32
    await db.commit()
    path = f"/vigilancia/sites/{site.id}/e2e-policy/"
    signer = Ed25519PrivateKey.generate()
    signed = _manifest(signer, site.id, 2)
    for disabled_site in (0, site.id + 1):
        monkeypatch.setattr(settings, "e2e_policy_pilot_site_id", disabled_site)
        assert (await citizen.get(path)).status_code == 404
        assert (await citizen.put(path, json=signed)).status_code == 404
    monkeypatch.setattr(settings, "e2e_policy_pilot_site_id", site.id)
    assert (await citizen.put(path, json=signed)).status_code == 200
    assert (await citizen.put(path, json=signed)).status_code == 200
    assert (await citizen.get(path)).json() == {**signed, "revision": 2}
    cfg = await citizen.get("/vigilancia/edge/config/", headers=edge_headers)
    assert cfg.json()["e2e_signed_recipients"] == {
        "payload": signed["payload"],
        "signature": signed["signature"],
    }
    assert (
        await citizen.put(path, json=_manifest(signer, site.id, 1))
    ).status_code == 409
    wrong_site = _manifest(signer, site.id + 1, 3)
    assert (await citizen.put(path, json=wrong_site)).status_code == 400
    new_authority = _manifest(Ed25519PrivateKey.generate(), site.id, 3)
    assert (await citizen.put(path, json=new_authority)).status_code == 409
    tampered = {**signed, "signature": "00" * 64}
    assert (await citizen.put(path, json=tampered)).status_code == 400

    original = app.dependency_overrides[require_user]
    app.dependency_overrides[require_user] = lambda: {"sub": "another-owner"}
    try:
        assert (await citizen.get(path)).status_code == 404
        assert (await citizen.put(path, json=signed)).status_code == 404
    finally:
        app.dependency_overrides[require_user] = original
