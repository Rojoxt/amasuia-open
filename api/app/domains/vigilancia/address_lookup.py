"""Geocodificación de direcciones explícitas del piloto de Lima."""

import asyncio
import http.client
import json
import logging
import re
from urllib.parse import urlencode

from app.config import settings

from .report_intent import normalized

log = logging.getLogger(__name__)
ADDRESS = re.compile(
    r"(?:direccion\s*:\s*)?((?:calle|avenida|jiron|pasaje) [a-z0-9 ]{2,55})"
    r"\s+(\d{1,5})\s*,\s*([a-z ]{3,45}?)(?:,\s*lima)?[. ]*",
    re.I,
)


def lookup(street, number, district):
    payload = {
        "QueryText": f"{street} {number}, {district}, Lima, Perú",
        "Filter": {"IncludeCountries": ["PER"]},
        "MaxResults": 3,
        "IntendedUse": "Storage",
        "Language": "es",
    }
    conn = http.client.HTTPSConnection("places.geo.us-east-1.amazonaws.com", timeout=3)
    try:
        path = "/v2/geocode?" + urlencode({"key": settings.location_geocode_key})
        conn.request(
            "POST", path, json.dumps(payload), {"Content-Type": "application/json"}
        )
        response = conn.getresponse()
        if response.status != 200:
            log.warning("geocode_status=%d", response.status)
            return None
        items = json.loads(response.read())["ResultItems"]
    finally:
        conn.close()
    if len(items) != 1:
        return None
    item = items[0]
    addr = item["Address"]
    if (
        item["PlaceType"] != "PointAddress"
        or addr.get("AddressNumber") != number
        or normalized(addr["Street"]) != street
        or normalized(addr["Locality"]) != district
        or addr["Region"]["Name"] != "Lima"
        or addr["Country"]["Code3"] != "PER"
        or item["MatchScores"]["Overall"] < 0.95
    ):
        return None
    lon, lat = item["Position"]
    if -19 < lat < 0 and -82 < lon < -68:
        return {"latitude": lat, "longitude": lon, "label": addr["Label"]}
    return None


STREET = re.compile(r"\b(?:calle|avenida|jiron|pasaje)\b")
EMBEDDED = re.compile(
    r"\b(?:calle|avenida|jiron|pasaje) [a-z0-9 ]{2,55} \d{1,5}\s*,\s*"
    r"[a-z ]{3,45}?(?=\s*(?:[,.;!?]|$|\b(?:ayer|anoche|hoy|a las|fue)\b))"
)


def address_fragment(text):
    line = normalized(text.strip().split("\n")[-1])
    if len(STREET.findall(line)) != 1:
        return None
    match = EMBEDDED.search(line)
    return match.group().strip() if match else None


async def resolve_address(text):
    match = ADDRESS.fullmatch(normalized(text.strip()))
    if not match or not settings.location_geocode_key:
        return None
    try:
        return await asyncio.wait_for(asyncio.to_thread(lookup, *match.groups()), 4)
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
        log.warning("geocode_unavailable")
        return None
