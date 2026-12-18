"""Spec GEO-IA §D Fase A: tectopia.yaml (ADR-0012) presente y coherente,
y el openapi.yaml exportado no queda desfasado del app real."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def test_tectopia_yaml_campos_obligatorios():
    data = yaml.safe_load((ROOT / "tectopia.yaml").read_text(encoding="utf-8"))
    for field in ("name", "group", "product", "owner", "capability", "runtime", "tier"):
        assert data.get(field), f"tectopia.yaml sin {field}"
    assert data["name"] == "amasuia-api"
    assert data["api"]["openapi"] == "openapi.yaml"
    # los shared services que consume deben estar declarados
    deps = set(data.get("depends_on") or [])
    assert {"comms-gateway", "media-gateway", "reniec-gateway"} <= deps


def test_openapi_exportado_no_desfasado():
    """Si alguien agrega rutas sin re-exportar, este test lo detecta:
    el conteo de paths del artefacto debe coincidir con el del app."""
    from app.main import app

    exported = yaml.safe_load((ROOT / "openapi.yaml").read_text(encoding="utf-8"))
    live = app.openapi()
    assert len(exported["paths"]) == len(live["paths"]), (
        "openapi.yaml desfasado — correr scripts/export_openapi.py"
    )
    assert set(exported["paths"]) == set(live["paths"])
