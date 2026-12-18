"""T28 — Heurística de rutas de escape sobre grafo OSM (sin ML).

Dada la última posición conocida de un sujeto trackeado + rumbo +
velocidad, consulta Overpass por la red vial local, construye el
grafo peatonal/vehicular y propone las rutas de escape más probables:
maximizan distancia ganada dentro del radio alcanzable sesgada por
el rumbo observado.

Fail-soft total: Overpass caído / sin red → ``available:false``.
Resultados cacheados en Redis por geohash+radio (la red vial no
cambia en minutos).
"""

import json
import logging
import math
from dataclasses import dataclass

import httpx

from app.config import settings
from app.core.cache import get_redis

log = logging.getLogger(__name__)

_OVERPASS_URL = "https://overpass-api.de/api/interpreter"
GRAPH_TTL_S = 600
ROUTES_TTL_S = 120


def _hav_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = (
        math.sin(dp / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    )
    return 2 * r * math.asin(math.sqrt(a))


def _bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


@dataclass
class RoadGraph:
    """Grafo vial local: nodos por coordenada redondeada + adyacencia."""

    nodes: dict[tuple[float, float], tuple[float, float]]  # key→(lat,lon)
    adj: dict[tuple[float, float], list[tuple[tuple[float, float], float]]]


def _key(lat: float, lon: float) -> tuple[float, float]:
    return (round(lat, 6), round(lon, 6))


def _build_graph(elements: list[dict]) -> RoadGraph:
    nodes: dict[tuple[float, float], tuple[float, float]] = {}
    edges: list[tuple[tuple[float, float], tuple[float, float]]] = []
    for el in elements:
        geom = el.get("geometry") or []
        pts = [
            (round(g["lat"], 6), round(g["lon"], 6)) for g in geom
        ]
        for la, lo in pts:
            nodes[(la, lo)] = (la, lo)
        for a, b in zip(pts, pts[1:], strict=False):
            if a != b:
                edges.append((a, b))
    adj: dict[tuple[float, float], list] = {k: [] for k in nodes}
    for a, b in edges:
        d = _hav_m(a[0], a[1], b[0], b[1])
        adj[a].append((b, d))
        adj[b].append((a, d))
    return RoadGraph(nodes=nodes, adj=adj)


async def _overpass(lat: float, lon: float, radius_m: int) -> list[dict]:
    """Vías drivable/paseables en el radio. Fail-soft → []."""
    q = (
        f'[out:json][timeout:20];'
        f'way(around:{radius_m},{lat},{lon})'
        f'["highway"~"^(motorway|trunk|primary|secondary|tertiary|'
        f'residential|service|unclassified|living_street)$"];'
        f'out geom;'
    )
    try:
        async with httpx.AsyncClient(timeout=25.0) as c:
            r = await c.post(
                getattr(settings, "osm_overpass_url", None) or _OVERPASS_URL,
                data={"data": q},
            )
            r.raise_for_status()
            return r.json().get("elements", [])
    except Exception as e:
        log.warning("overpass falló: %s", e)
        return []


def _graph_cache_key(lat: float, lon: float, radius_m: int) -> str:
    return f"amasuia:osm:g:{int(lat*100)}:{int(lon*100)}:{radius_m}"


async def _load_graph(lat: float, lon: float, radius_m: int) -> RoadGraph | None:
    key = _graph_cache_key(lat, lon, radius_m)
    try:
        raw = await get_redis().get(key)
        if raw:
            d = json.loads(raw)
            nodes = {
                (float(n[0]), float(n[1])): (float(n[0]), float(n[1]))
                for n in d["nodes"]
            }
            adj = {
                (float(a[0]), float(a[1])): [
                    ((float(b[0]), float(b[1])), float(w)) for b, w in v
                ]
                for a, v in d["adj"].items()
            }
            return RoadGraph(nodes=nodes, adj=adj)
    except Exception as e:
        log.debug("_load_graph: %s", e)
    elements = await _overpass(lat, lon, radius_m)
    if not elements:
        return None
    g = _build_graph(elements)
    if not g.nodes:
        return None
    try:
        payload = {
            "nodes": [[la, lo] for la, lo in g.nodes],
            "adj": [
                [[a[0], a[1]], [([b[0], b[1]], w) for b, w in v]]
                for a, v in g.adj.items()
            ],
        }
        await get_redis().set(key, json.dumps(payload), ex=GRAPH_TTL_S)
    except Exception as e:
        log.debug("_load_graph: %s", e)
    return g


async def escape_routes(
    lat: float,
    lon: float,
    bearing: float | None,
    speed_mps: float | None,
    *,
    radius_m: int = 800,
    top_k: int = 2,
) -> dict:
    """Rutas de escape candidatas como GeoJSON LineString.

    Heurística: Dijkstra desde el nodo más cercano al último punto
    conocido; los nodos candidatos son los que están a ≥50% del radio
    alcanzable. Score = distancia_desde_origen × (0.55 + 0.45·cosΔ
    rumbo) — premia alejarse y seguir el rumbo observado.
    """
    g = await _load_graph(lat, lon, radius_m)
    if g is None or not g.nodes:
        return {"available": False, "reason": "sin_red_osm"}

    # Origen: nodo del grafo más cercano al último punto conocido.
    src = min(g.nodes, key=lambda k: _hav_m(lat, lon, k[0], k[1]))
    if _hav_m(lat, lon, src[0], src[1]) > 120:
        return {"available": False, "reason": "fuera_de_red"}

    # Dijkstra con padres.
    dist = {src: 0.0}
    parent: dict = {}
    import heapq

    pq = [(0.0, src)]
    while pq:
        d, u = heapq.heappop(pq)
        if d > dist.get(u, math.inf):
            continue
        for v, w in g.adj.get(u, []):
            nd = d + w
            if nd < dist.get(v, math.inf):
                dist[v] = nd
                parent[v] = u
                heapq.heappush(pq, (nd, v))

    # Alcanzable en el horizonte del tracking: velocidad × margen.
    horizon = min(
        max((speed_mps or 0) * 300 + settings.tracking_margin_m, 400.0),
        float(radius_m),
    )
    bearing = bearing if bearing is not None else 0.0

    scored = []
    for node, d in dist.items():
        if d < horizon * 0.5 or node == src:
            continue
        node_bearing = _bearing_deg(src[0], src[1], node[0], node[1])
        cos_d = math.cos(math.radians(node_bearing - bearing))
        score = d * (0.55 + 0.45 * cos_d)
        scored.append((score, d, node))
    scored.sort(reverse=True)
    if not scored:
        return {"available": False, "reason": "sin_ruta_alcanzable"}

    out = []
    for score, d, node in scored[:top_k]:
        path = [node]
        while path[-1] in parent:
            path.append(parent[path[-1]])
        path.reverse()
        coords = [[round(lo, 6), round(la, 6)] for la, lo in path]
        out.append(
            {
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": coords},
                "properties": {
                    "distance_m": int(d),
                    "eta_s": int(d / max(speed_mps or 1.4, 1.4)),
                    "score": round(score, 1),
                },
            }
        )
    return {"available": True, "routes": out, "origin": src, "horizon_m": int(horizon)}
