"""Currency for the sales dashboard. Everything is stored in AED and converted only for display.

- USD: the dirham is pegged to the dollar at 3.6725 AED per USD (fixed by the UAE Central Bank), so it's exact.
- INR: a live daily rate from Frankfurter (free, no key, European Central Bank data), cached for 12 hours.
  If that can't be reached, a fallback rate is used and marked as approximate.
"""
import os
import time

import httpx

AED_PER_USD = 3.6725
FALLBACK_INR_PER_USD = float(os.getenv("INR_PER_USD", "88.0"))
_cache = {"t": 0.0, "inr_per_usd": None, "date": None}


def rates() -> dict:
    """How many units of each currency one AED buys."""
    if time.time() - _cache["t"] > 12 * 3600:
        for url in ("https://api.frankfurter.app/latest?from=USD&to=INR",
                    "https://api.frankfurter.dev/v1/latest?base=USD&symbols=INR"):
            try:
                r = httpx.get(url, timeout=6)
                data = r.json()
                _cache.update(t=time.time(), inr_per_usd=float(data["rates"]["INR"]), date=data.get("date"))
                break
            except Exception:
                continue
        else:
            _cache["t"] = time.time() - 11 * 3600        # retry in about an hour
    inr = _cache["inr_per_usd"]
    return {
        "base": "AED",
        "rates": {"AED": 1.0, "USD": 1 / AED_PER_USD, "INR": (inr or FALLBACK_INR_PER_USD) / AED_PER_USD},
        "inr_live": inr is not None, "inr_date": _cache["date"],
    }


def to_aed(amount: float, currency: str) -> float:
    r = rates()["rates"].get(currency.upper())
    if not r:
        raise ValueError(f"Unsupported currency {currency}. Use AED, USD or INR.")
    return amount / r
