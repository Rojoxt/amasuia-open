"""Catálogo UBIGEO: unidades político-administrativas y polígonos distritales.

`geo_units` guarda los 3 niveles (departamento/provincia/distrito) con
la jerarquía INEI: dep "15", prov "1501", dist "150137". El catálogo se
siembra desde scripts/seed_geo.py (fuente: peru-geojson, MPL-2.0).

`geo_districts` guarda el polígono de cada distrito — habilita el
reverse-geocode lat/lon → ubigeo (point-in-polygon PostGIS) para que
los sitios ciudadanos queden jurisdiccionados sin pedir el código.
"""

from geoalchemy2 import Geometry
from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db_base import Base


class GeoUnit(Base):
    """Departamento (2d), provincia (4d) o distrito (6d) INEI."""

    __tablename__ = "geo_units"

    code: Mapped[str] = mapped_column(String(6), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    level: Mapped[int] = mapped_column(Integer, nullable=False)  # 1|2|3
    parent_code: Mapped[str | None] = mapped_column(String(4), index=True)


class GeoDistrict(Base):
    """Polígono oficial del distrito — solo nivel 3 necesita geometría."""

    __tablename__ = "geo_districts"

    code: Mapped[str] = mapped_column(
        String(6), ForeignKey("geo_units.code"), primary_key=True
    )
    geom = mapped_column(Geometry("MULTIPOLYGON", srid=4326), nullable=False)
