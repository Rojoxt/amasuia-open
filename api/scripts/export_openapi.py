"""Exporta el contrato OpenAPI real de la app FastAPI a openapi.yaml —
spec GEO-IA §D Fase A. El artefacto se copia a
foundation/contracts/openapi/amasuia-api/ (repo TectopiaPeru/contracts)
en el PR de registro del servicio. Correr en Docker:

    docker exec amasuia-api-dev-1 sh -c "cd /app && python scripts/export_openapi.py"
"""

import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.main import app  # noqa: E402


def main() -> None:
    spec = app.openapi()
    out = Path(__file__).resolve().parent.parent / "openapi.yaml"
    out.write_text(
        yaml.dump(spec, sort_keys=False, allow_unicode=True), encoding="utf-8"
    )
    paths = len(spec.get("paths", {}))
    print(f"openapi.yaml: {paths} paths exportados")


if __name__ == "__main__":
    main()
