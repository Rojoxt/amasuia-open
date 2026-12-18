"""Registro central de modelos — importar aquí todo dominio con tablas.

Alembic (env.py) y tests importan `app.models` para poblar `Base.metadata`.
"""

from app.core.db_base import Base  # noqa: F401
from app.domains.geo import models as _geo  # noqa: F401
from app.domains.vigilancia import models as _vigilancia  # noqa: F401
