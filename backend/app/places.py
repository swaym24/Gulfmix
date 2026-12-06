"""Real business details from OpenStreetMap (Nominatim). Free, no key, no card.

Usage policy (https://operations.osmfoundation.org/policies/nominatim/):
at most 1 request per second, a real User-Agent, cache results, show attribution.
"""
import asyncio
import time

import httpx

NOMINATIM = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "GulfMix/1.0 (review analysis portfolio project; github.com/swaym24/Gulfmix)"
ATTRIBUTION = "Business details © OpenStreetMap contributors (ODbL)"

_cache: dict[str, tuple[float, list]] = {}
_lock = asyncio.Lock()
_last_call = 0.0
CACHE_SECONDS = 24 * 3600

ADDRESS_PARTS = ["house_number", "road", "neighbourhood", "suburb", "quarter", "city_district", "city", "town", "state"]


def _clean(place: dict) -> dict:
    tags = place.get("extratags") or {}
    addr = place.get("address") or {}
    parts = []
    for k in ADDRESS_PARTS:
        v = addr.get(k)
        if v and v not in parts:
            parts.append(v)
    name = place.get("name") or (place.get("display_name") or "").split(",")[0]
    kind = (place.get("type") or "").replace("_", " ")
    cuisine = tags.get("cuisine", "").replace("_", " ").replace(";", ", ")
    lat, lon = float(place["lat"]), float(place["lon"])
    return {
        "id": f'{place.get("osm_type", "")}/{place.get("osm_id", "")}',
        "name": name,
        "name_ar": (place.get("namedetails") or {}).get("name:ar", ""),
        "kind": kind,
        "cuisine": cuisine,
        "address": ", ".join(parts) or place.get("display_name", ""),
        "area": addr.get("suburb") or addr.get("neighbourhood") or addr.get("quarter") or addr.get("city") or "",
        "phone": tags.get("phone") or tags.get("contact:phone") or "",
        "website": tags.get("website") or tags.get("contact:website") or "",
        "instagram": tags.get("contact:instagram") or "",
        "opening_hours": tags.get("opening_hours", ""),
        "lat": lat,
        "lon": lon,
        "osm_url": f'https://www.openstreetmap.org/{place.get("osm_type", "node")}/{place.get("osm_id", "")}',
    }


async def search(query: str, limit: int = 8) -> list[dict]:
    """Find businesses in the UAE matching the name."""
    global _last_call
    q = " ".join(query.split())[:100]
    key = q.lower()
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return hit[1]

    params = {
        "q": q, "countrycodes": "ae", "format": "jsonv2", "limit": limit,
        "addressdetails": 1, "extratags": 1, "namedetails": 1, "accept-language": "en",
    }
    async with _lock:                      # keep to 1 request per second
        wait = 1.0 - (time.time() - _last_call)
        if wait > 0:
            await asyncio.sleep(wait)
        async with httpx.AsyncClient(timeout=12, headers={"User-Agent": USER_AGENT}) as client:
            r = await client.get(NOMINATIM, params=params)
        _last_call = time.time()
    r.raise_for_status()
    places = [_clean(p) for p in r.json()]
    _cache[key] = (time.time(), places)
    return places
