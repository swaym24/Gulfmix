"""Real business details from OpenStreetMap. Free, no key, no card.

- A business name (Nominatim): the best match first, other matches after it.
- Places in an area, e.g. cafés in JLT (Nominatim finds the area, Overpass lists the places in it).
- Type filters: food and drink, shops, clothing, hotels, services.

Usage policy (https://operations.osmfoundation.org/policies/nominatim/):
at most 1 request per second, a real User-Agent, cache results, show attribution.
"""
import asyncio
import time

import httpx

NOMINATIM = "https://nominatim.openstreetmap.org/search"
OVERPASS = "https://overpass-api.de/api/interpreter"

# OpenStreetMap tags for each type of business
CATEGORIES = {
    "food": {"label": "Food and drink", "amenity": ["restaurant", "cafe", "fast_food", "food_court", "ice_cream", "bar", "pub"],
             "shop": ["bakery", "pastry", "confectionery", "coffee", "tea", "deli"]},
    "clothing": {"label": "Clothing", "shop": ["clothes", "shoes", "fashion", "boutique", "jewelry", "bag",
                                               "fashion_accessories", "tailor", "watches"]},
    "shops": {"label": "Shops", "shop": ["supermarket", "convenience", "mall", "department_store", "electronics", "mobile_phone",
                                         "furniture", "perfumery", "cosmetics", "gift", "books", "toys", "sports", "optician",
                                         "hardware", "florist", "pet", "variety_store", "chemist"]},
    "hotels": {"label": "Hotels", "tourism": ["hotel", "motel", "guest_house", "hostel", "apartment"]},
    "services": {"label": "Services", "shop": ["hairdresser", "beauty", "massage", "laundry", "dry_cleaning", "car_repair", "tattoo"],
                 "amenity": ["clinic", "dentist", "pharmacy", "car_wash", "doctors", "veterinary"], "leisure": ["fitness_centre"]},
}


def category_of(key: str, value: str) -> str:
    for cat, tags in CATEGORIES.items():
        if value in tags.get(key, []):
            return cat
    return "shops" if key == "shop" else ""
USER_AGENT = "GulfMix/1.0 (review analysis portfolio project; github.com/swaym24/Gulfmix)"
ATTRIBUTION = "Business details © OpenStreetMap contributors (ODbL)"

_cache: dict[str, tuple[float, list]] = {}
_locks: dict = {}


def _get_lock():
    """One lock per event loop (created lazily: Python 3.9 ties locks to the loop that exists when they're made)."""
    loop = asyncio.get_event_loop()
    if loop not in _locks:
        _locks[loop] = asyncio.Lock()
    return _locks[loop]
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
    osm_key = place.get("category") or place.get("class") or ""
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
        "category": category_of(osm_key, place.get("type") or ""),
    }


async def _polite_get(client, url, **kw):
    """At most one request a second to the free OpenStreetMap services."""
    global _last_call
    async with _get_lock():
        wait = 1.0 - (time.time() - _last_call)
        if wait > 0:
            await asyncio.sleep(wait)
        try:
            return await (client.post(url, **kw) if kw.get("data") else client.get(url, **kw))
        finally:
            _last_call = time.time()


async def search(query: str, limit: int = 8, category: str = "") -> list:
    """Businesses in the UAE matching a name, best match first, optionally only one type of business."""
    places = await _search_names(query, limit)
    if category in CATEGORIES:
        places = [p for p in places if p.get("category") == category]
    return places


async def _search_names(query: str, limit: int = 8) -> list:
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
    async with _get_lock():                      # keep to 1 request per second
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


def _area_cache_key(area, category):
    return f"area|{area.lower()}|{category}"


def overpass_query(bbox: tuple, category: str, limit: int = 60) -> str:
    """bbox = (south, west, north, east)."""
    s, w, n, e = bbox
    cats = [category] if category in CATEGORIES else list(CATEGORIES)
    parts = []
    for c in cats:
        for k, values in CATEGORIES[c].items():
            if k == "label":
                continue
            parts.append(f'nwr["{k}"~"^({"|".join(values)})$"]["name"]({s},{w},{n},{e});')
    return f"[out:json][timeout:25];({''.join(parts)});out center tags {limit};"


def _from_overpass(el: dict) -> dict:
    tags = el.get("tags") or {}
    lat = el.get("lat") or (el.get("center") or {}).get("lat")
    lon = el.get("lon") or (el.get("center") or {}).get("lon")
    key = next((k for k in ("amenity", "shop", "tourism", "leisure") if k in tags), "")
    street = " ".join(x for x in (tags.get("addr:housenumber", ""), tags.get("addr:street", "")) if x).strip()
    area = tags.get("addr:suburb") or tags.get("addr:district") or tags.get("addr:city") or ""
    return {
        "id": f'{el.get("type")}/{el.get("id")}', "name": tags.get("name:en") or tags.get("name", ""),
        "name_ar": tags.get("name:ar", ""), "kind": (tags.get(key, "") or "").replace("_", " "),
        "cuisine": tags.get("cuisine", "").replace("_", " ").replace(";", ", "),
        "address": ", ".join(x for x in (street, area) if x), "area": area,
        "phone": tags.get("phone") or tags.get("contact:phone") or "", "website": tags.get("website") or tags.get("contact:website") or "",
        "instagram": tags.get("contact:instagram") or "", "opening_hours": tags.get("opening_hours", ""),
        "lat": float(lat) if lat else 0.0, "lon": float(lon) if lon else 0.0,
        "osm_url": f'https://www.openstreetmap.org/{el.get("type")}/{el.get("id")}',
        "category": category_of(key, tags.get(key, "")),
    }


async def in_area(area: str, category: str = "", limit: int = 60) -> dict:
    """Places of one type (or all types) inside an area such as 'JLT' or 'Al Barsha'."""
    area = " ".join(area.split())[:80]
    ck = _area_cache_key(area, category)
    hit = _cache.get(ck)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return hit[1]
    async with httpx.AsyncClient(timeout=30, headers={"User-Agent": USER_AGENT}) as client:
        r = await _polite_get(client, NOMINATIM, params={"q": area, "countrycodes": "ae", "format": "jsonv2", "limit": 1,
                                                          "accept-language": "en"})
        r.raise_for_status()
        found = r.json()
        if not found:
            return {"area": None, "places": []}
        a = found[0]
        south, north, west, east = (float(x) for x in a["boundingbox"])
        lat, lon = float(a["lat"]), float(a["lon"])
        # a whole city is too big to list; keep about 3 km around its centre
        if north - south > 0.06 or east - west > 0.06:
            south, north, west, east = lat - 0.027, lat + 0.027, lon - 0.03, lon + 0.03
        r = await _polite_get(client, OVERPASS, data={"data": overpass_query((south, west, north, east), category, limit)})
        r.raise_for_status()
        els = r.json().get("elements", [])
    seen, places = set(), []
    for el in els:
        p = _from_overpass(el)
        k = (p["name"].lower(), round(p["lat"], 4), round(p["lon"], 4))
        if p["name"] and k not in seen:
            seen.add(k)
            places.append(p)
    places.sort(key=lambda p: (p["lat"] - lat) ** 2 + (p["lon"] - lon) ** 2)
    result = {"area": {"name": a.get("name") or a.get("display_name", "").split(",")[0], "lat": lat, "lon": lon}, "places": places}
    _cache[ck] = (time.time(), result)
    return result


# ---------- Google-style search: one word, everything related ----------

OVERPASS_SERVERS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter",
                    "https://overpass.private.coffee/api/interpreter"]
DUBAI = (24.79, 54.89, 25.36, 55.58)                    # south, west, north, east: Dubai and its edges
AREA_TYPES = {"suburb", "neighbourhood", "quarter", "city_district", "residential", "district", "town", "village",
              "city", "borough", "hamlet", "island", "commercial"}
KEYWORD_CATEGORY = [
    ("food", r"caf[eé]|coffee|restaurant|food|karak|tea|shawarma|burger|pizza|bakery|biryani|grill|sushi|juice|dessert|eat"),
    ("clothing", r"cloth|fashion|boutique|shoe|abaya|jewel|wear|tailor|kandura"),
    ("hotels", r"hotel|resort|hostel|stay"),
    ("services", r"salon|spa|barber|clinic|dent|laundry|gym|beauty|car wash|pharmacy|nail"),
    ("shops", r"shop|store|supermarket|market|mall|electronic|perfume|grocery|mobile"),
]


def _keyword_category(q: str) -> str:
    import re
    for cat, pat in KEYWORD_CATEGORY:
        if re.search(pat, q, re.I):
            return cat
    return ""


def _safe(q: str) -> str:
    import re
    return re.sub(r"[^\w\s؀-ۿ'-]", "", q).strip()[:40]


async def _overpass(client, query: str) -> list:
    """Asks every free Overpass server at once and takes the first good answer (one busy server no longer slows search)."""
    async def one(url):
        r = await client.post(url, data={"data": query}, timeout=18)
        if r.status_code != 200:
            raise RuntimeError(f"{url} answered {r.status_code}")
        return r.json().get("elements", [])
    tasks = [asyncio.create_task(one(u)) for u in OVERPASS_SERVERS]
    last_error = None
    try:
        for fut in asyncio.as_completed(tasks):
            try:
                return await fut
            except Exception as e:
                last_error = e
    finally:
        for t in tasks:
            t.cancel()
    raise RuntimeError(str(last_error) or "no map server answered")


async def _nominatim(client, q: str, limit: int = 20, dubai_first: bool = True) -> list:
    params = {"q": q, "countrycodes": "ae", "format": "jsonv2", "limit": limit, "addressdetails": 1, "extratags": 1,
              "namedetails": 1, "accept-language": "en"}
    if dubai_first:
        params["viewbox"] = f"{DUBAI[1]},{DUBAI[2]},{DUBAI[3]},{DUBAI[0]}"      # prefer Dubai, still allow elsewhere
    r = await _polite_get(client, NOMINATIM, params=params)
    return r.json() if r.status_code == 200 else []


def _is_area(a: dict) -> bool:
    kind = (a.get("addresstype") or a.get("type") or "").lower()
    return kind in AREA_TYPES or a.get("category") in ("place", "boundary")


async def _find_area(client, q: str):
    """'barsha' -> Al Barsha. At most two quick lookups."""
    tries = [f"{q}, Dubai"] + ([f"Al {q}, Dubai"] if not q.lower().startswith("al ") else [])
    for t in tries:
        for a in await _nominatim(client, t, 3):
            if _is_area(a):
                return a
    return None


def _rank(p: dict, q: str) -> tuple:
    n, ql = p["name"].lower(), q.lower()
    return (0 if n == ql else 1 if n.startswith(ql) else 2 if ql in n else 3,
            (p["lat"] - 25.2) ** 2 + (p["lon"] - 55.27) ** 2)


async def smart(q: str, category: str = "") -> dict:
    """One search box like Google: business names, types of place and areas, all at once."""
    q = " ".join(q.split())[:80]
    ck = f"smart|{q.lower()}|{category}"
    hit = _cache.get(ck)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return hit[1]

    import re
    m = re.match(r"^(.*?)\s+(?:in|near|at|around)\s+(.+)$", q, re.I)
    what, where = (m.group(1), m.group(2)) if m else (q, "")
    cat = category or _keyword_category(what)
    word = _safe(what)

    found, area = [], None
    async with httpx.AsyncClient(timeout=15, headers={"User-Agent": USER_AGENT}) as client:
        if where:
            area = await _find_area(client, where)
        else:
            # one quick lookup answers most searches: names ("chai spot"), types ("burger", "cafes") and areas ("barsha")
            raw = await _nominatim(client, what if "dubai" in what.lower() else f"{what} Dubai", 30)
            areas = [a for a in raw if _is_area(a)]
            if areas and word.lower() in (areas[0].get("name") or "").lower():
                area = areas[0]
            else:
                found = [_clean(p) for p in raw if not _is_area(p)]
                if not found:                                  # nothing near Dubai: try the whole UAE
                    found = [_clean(p) for p in await _nominatim(client, what, 15, dubai_first=False) if not _is_area(p)]
        if area:                                               # everything of the type (or with the name) in the area
            south, north, west, east = (float(x) for x in area["boundingbox"])
            lat, lon = float(area["lat"]), float(area["lon"])
            if north - south > 0.06 or east - west > 0.06:
                south, north, west, east = lat - 0.027, lat + 0.027, lon - 0.03, lon + 0.03
            box = f"({south},{west},{north},{east})"
            parts = []
            if where and word and not cat:                     # "karak in jlt": names and cuisines with the word
                rx = word.replace("'", "")
                parts += [f'nwr["name"~"{rx}",i]["name"]{box};', f'nwr["cuisine"~"{rx}",i]["name"]{box};']
            else:
                for c in ([cat] if cat in CATEGORIES else list(CATEGORIES)):
                    for k, values in CATEGORIES[c].items():
                        if k != "label":
                            parts.append(f'nwr["{k}"~"^({"|".join(values)})$"]["name"]{box};')
            els = await _overpass(client, f"[out:json][timeout:15];({''.join(parts)});out center tags 80;")
            found = [_from_overpass(el) for el in els]

    seen, out = set(), []
    for p in found:
        if not p.get("name"):
            continue
        k = (p["name"].lower(), round(p["lat"], 3), round(p["lon"], 3))
        if k in seen or (cat and p.get("category") and p["category"] != cat):
            continue
        seen.add(k)
        out.append(p)
    out.sort(key=lambda p: _rank(p, word or q))
    found = out
    result = {"query": q, "area": ({"name": area.get("name") or area.get("display_name", "").split(",")[0],
                                    "lat": float(area["lat"]), "lon": float(area["lon"])} if area else None),
              "category": cat, "places": found[:60]}
    _cache[ck] = (time.time(), result)
    return result
