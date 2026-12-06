"""Foodics POS connection: the restaurant clicks Connect, approves on Foodics, and daily sales sync by themselves.

Off until you have a Foodics developer app. To get one, email Foodics support with the scopes you need
(orders, branches: read only), your redirect URL (https://<your-api>/integrations/foodics/callback) and website URL.
They create the app and a sandbox account. Then set in backend/.env and on Render:
    FOODICS_CLIENT_ID, FOODICS_CLIENT_SECRET, FOODICS_ENV=sandbox (or production),
    FOODICS_REDIRECT_URL=https://<your-api>/integrations/foodics/callback, FRONTEND_URL=https://<your-site>
Built from Foodics' public API v5 documentation; test it in the Foodics sandbox before using it with clients.
"""
import asyncio
import os
from collections import defaultdict
from datetime import date, timedelta

import httpx

ORDER_TYPES = {1: "dine-in", 2: "takeaway", 3: "delivery", 4: "drive-thru"}
CLOSED = 4                     # Foodics order status 4 = closed (paid). Others (void, returned, draft) aren't sales.


def enabled() -> bool:
    return bool(os.getenv("FOODICS_CLIENT_ID") and os.getenv("FOODICS_CLIENT_SECRET") and os.getenv("FOODICS_REDIRECT_URL"))


def _hosts():
    sandbox = os.getenv("FOODICS_ENV", "sandbox").lower() != "production"
    return (("https://console-sandbox.foodics.com", "https://api-sandbox.foodics.com") if sandbox
            else ("https://console.foodics.com", "https://api.foodics.com"))


def authorize_url(state: str) -> str:
    console, _ = _hosts()
    return f"{console}/authorize?client_id={os.environ['FOODICS_CLIENT_ID']}&state={state}"


async def exchange_code(code: str) -> str:
    _, api = _hosts()
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.post(f"{api}/oauth/token", json={
            "grant_type": "authorization_code", "code": code,
            "client_id": os.environ["FOODICS_CLIENT_ID"], "client_secret": os.environ["FOODICS_CLIENT_SECRET"],
            "redirect_uri": os.environ["FOODICS_REDIRECT_URL"]})
    r.raise_for_status()
    return r.json()["access_token"]


async def daily_sales(token: str, start: date, end: date) -> list:
    """Closed orders from start to end, added up per day, branch and order type."""
    _, api = _hosts()
    totals = defaultdict(lambda: [0.0, 0])
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    async with httpx.AsyncClient(timeout=30, headers=headers) as client:
        d = start
        while d <= end:
            page = 1
            while True:
                r = await client.get(f"{api}/v5/orders", params={"filter[business_date]": d.isoformat(),
                                                                 "include": "branch", "page": page})
                if r.status_code == 429:                   # Foodics limit: wait and retry
                    await asyncio.sleep(20)
                    continue
                r.raise_for_status()
                body = r.json()
                for o in body.get("data", []):
                    if o.get("status") != CLOSED:
                        continue
                    branch = ((o.get("branch") or {}).get("name") or "").strip()
                    key = (d, branch, ORDER_TYPES.get(o.get("type"), ""))
                    totals[key][0] += float(o.get("total_price") or 0)
                    totals[key][1] += 1
                if not (body.get("links") or {}).get("next"):
                    break
                page += 1
                await asyncio.sleep(0.7)                   # stay under 90 requests a minute
            d += timedelta(days=1)
            await asyncio.sleep(0.7)
    return [{"day": k[0], "branch": k[1], "channel": k[2], "amount": round(v[0], 2), "orders": v[1]} for k, v in totals.items()]
