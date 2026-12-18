"""T28: heurística de rutas de escape sobre grafo OSM."""

from datetime import UTC, datetime

import pytest
from geoalchemy2 import WKTElement

from app.domains.vigilancia.osm_routes import (
    RoadGraph,
    _build_graph,
    escape_routes,
)
from app.main import app

LAT, LON = -12.0464, -77.0428


def _grid_graph() -> RoadGraph:
    """Grafo sintético: cuadrícula de ~1.1km alrededor del origen."""
    nodes = {}
    adj = {}
    for i in range(11):  # 0..10 → ~1.2km norte
        for j in range(11):
            k = (round(LAT + i * 0.001, 6), round(LON + j * 0.001, 6))
            nodes[k] = k
            adj[k] = []
    for i in range(11):
        for j in range(11):
            k = (round(LAT + i * 0.001, 6), round(LON + j * 0.001, 6))
            for di, dj in ((1, 0), (0, 1)):
                ni, nj = i + di, j + dj
                if ni < 11 and nj < 11:
                    nk = (round(LAT + ni * 0.001, 6), round(LON + nj * 0.001, 6))
                    adj[k].append((nk, 111.0))
    return RoadGraph(nodes=nodes, adj=adj)


@pytest.fixture
def fake_graph(monkeypatch):
    async def _fake(lat, lon, radius_m):
        return _grid_graph()

    monkeypatch.setattr(
        "app.domains.vigilancia.osm_routes._load_graph", _fake
    )


async def test_escape_routes_devuelve_linestrings(fake_graph):
    r = await escape_routes(LAT, LON, bearing=0.0, speed_mps=5.0)
    assert r["available"] is True
    assert len(r["routes"]) >= 1
    feat = r["routes"][0]
    assert feat["geometry"]["type"] == "LineString"
    assert len(feat["geometry"]["coordinates"]) >= 2
    # coords GeoJSON: [lon, lat]
    assert feat["geometry"]["coordinates"][0][0] == pytest.approx(LON, abs=0.01)
    assert feat["properties"]["distance_m"] > 0


async def test_escape_routes_sin_grafo(monkeypatch):
    async def _none(lat, lon, radius_m):
        return None

    monkeypatch.setattr(
        "app.domains.vigilancia.osm_routes._load_graph", _none
    )
    r = await escape_routes(LAT, LON, None, None)
    assert r == {"available": False, "reason": "sin_red_osm"}


def test_build_graph_desde_overpass():
    elements = [
        {
            "type": "way",
            "geometry": [
                {"lat": LAT, "lon": LON},
                {"lat": LAT + 0.001, "lon": LON},
                {"lat": LAT + 0.001, "lon": LON + 0.001},
            ],
        }
    ]
    g = _build_graph(elements)
    assert len(g.nodes) == 3
    src = (LAT, LON)
    assert len(g.adj[src]) == 1


# ── Endpoint staff ───────────────────────────────────────────────


async def test_escape_route_endpoint(client, db, monkeypatch):
    from app.core.auth import StaffScope, staff_scope
    from app.domains.vigilancia.models import (
        Incident,
        Site,
        TrackingSession,
    )

    app.dependency_overrides[staff_scope] = lambda: StaffScope(
        "police-1", None
    )
    site = Site(
        owner_user_id="citizen-esc",
        name="Casa",
        type="home",
        municipal_opt_in=True,
        municipal_opt_in_at=datetime.now(UTC),
        geom=WKTElement(f"POINT({LON} {LAT})", srid=4326),
    )
    db.add(site)
    await db.flush()
    inc = Incident(
        site_id=site.id,
        geom=site.geom,
        kind="person",
        severity="high",
        district_code=None,
    )
    db.add(inc)
    await db.flush()
    sess = TrackingSession(
        incident_id=inc.id,
        status="active",
        last_geom=WKTElement(f"POINT({LON} {LAT})", srid=4326),
        speed_mps=4.0,
        subject_attrs={"_bearing": 90.0},
    )
    db.add(sess)
    await db.commit()

    async def _fake_routes(lat, lon, bearing, speed, **kw):
        return {
            "available": True,
            "routes": [
                {
                    "type": "Feature",
                    "geometry": {
                        "type": "LineString",
                        "coordinates": [[LON, LAT], [LON + 0.01, LAT]],
                    },
                    "properties": {"distance_m": 900, "eta_s": 225},
                }
            ],
        }

    monkeypatch.setattr(
        "app.domains.vigilancia.osm_routes.escape_routes", _fake_routes
    )
    r = await client.get(
        f"/vigilancia/incidents/{inc.id}/tracking/{sess.id}/escape-route/"
    )
    assert r.status_code == 200
    body = r.json()
    assert body["available"] is True
    # persistido en subject_attrs → el mapa lo pinta en /tracking/
    await db.refresh(sess)
    assert sess.subject_attrs["escape_route"]["type"] == "LineString"
    app.dependency_overrides.pop(staff_scope, None)


async def test_escape_route_sin_sesion_404(client, db):
    from app.core.auth import StaffScope, staff_scope

    app.dependency_overrides[staff_scope] = lambda: StaffScope(
        "police-1", None
    )
    r = await client.get(
        "/vigilancia/incidents/99999/tracking/1/escape-route/"
    )
    assert r.status_code == 404
    app.dependency_overrides.pop(staff_scope, None)
