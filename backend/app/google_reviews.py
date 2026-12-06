"""Fetch a business's latest public Google reviews through SerpApi (free plan: 250 searches a month, no card).

Each business costs 2 searches: one to find the place, one for up to 60 newest reviews.
Results are cached for 6 hours so clicking Analyse again doesn't use more searches.
Set SERPAPI_KEY in backend/.env (and on Render). Without it, people paste reviews instead.
"""
import os
import time
from typing import Optional

import httpx

SERPAPI = "https://serpapi.com/search.json"
DUBAI = "@25.2048,55.2708,11z"          # search around Dubai
CACHE_SECONDS = 6 * 3600
_cache: dict = {}


def enabled() -> bool:
    return bool(os.getenv("SERPAPI_KEY", "").strip())


class ReviewsError(Exception):
    """A message that is safe to show to the person."""


async def _get(client: httpx.AsyncClient, params: dict) -> dict:
    params = {**params, "api_key": os.getenv("SERPAPI_KEY", "").strip()}
    r = await client.get(SERPAPI, params=params)
    data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    if r.status_code == 429 or "run out of searches" in str(data.get("error", "")).lower():
        raise ReviewsError("This month's free review searches are used up. Paste the reviews instead, or try next month.")
    if r.status_code == 401 or "invalid api key" in str(data.get("error", "")).lower():
        raise ReviewsError("The SERPAPI_KEY in the backend settings isn't valid.")
    if r.status_code >= 400:
        raise ReviewsError("Couldn't fetch reviews just now. Try again in a minute, or paste them instead.")
    return data


def _review_text(r: dict) -> str:
    ex = r.get("extracted_snippet") or {}
    return (ex.get("original") or r.get("snippet") or "").strip()


async def fetch(name: str, address: str = "", limit: int = 60) -> dict:
    """Return {"place": {...}, "reviews": [{"text", "rating", "date"}]} for the best match of name + address."""
    if not enabled():
        raise ReviewsError("Automatic reviews are off. Add SERPAPI_KEY to the backend settings.")
    key = f"{name}|{address}".lower().strip()
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return hit[1]

    async with httpx.AsyncClient(timeout=30) as client:
        query = f"{name} {address}".strip() if address else f"{name} Dubai"
        found = await _get(client, {"engine": "google_maps", "type": "search", "q": query, "ll": DUBAI, "hl": "en"})
        place: Optional[dict] = found.get("place_results") or (found.get("local_results") or [None])[0]
        if not place or not (place.get("data_id") or place.get("place_id")):
            raise ReviewsError(f"Couldn't find {name} on Google Maps. Check the spelling, or paste the reviews instead.")

        ident = {"data_id": place["data_id"]} if place.get("data_id") else {"place_id": place["place_id"]}
        data = await _get(client, {"engine": "google_maps_reviews", **ident, "sort_by": "newestFirst",
                                   "num": min(limit, 60), "hl": "en"})

    reviews = [{"text": _review_text(r), "rating": r.get("rating"), "date": r.get("iso_date") or r.get("date", ""),
                "replied": bool(r.get("response"))}
               for r in data.get("reviews", [])]
    reviews = [r for r in reviews if r["text"]]
    info = data.get("place_info") or {}
    result = {
        "place": {
            "name": info.get("title") or place.get("title") or name,
            "address": info.get("address") or place.get("address") or address,
            "rating": info.get("rating") or place.get("rating"),
            "total_reviews": info.get("reviews") or place.get("reviews"),
        },
        "reviews": reviews,
    }
    _cache[key] = (time.time(), result)
    return result
