"""Made-up appointments for a two-branch salon, so people can see the Appointments page before adding their own.

No-shows follow patterns that are common in real booking data: bookings made far ahead, first visits,
customers who missed before, cheap quick services, early-morning and late slots, and Ramadan afternoons.
"""
import math
import random
from datetime import date, datetime, timedelta

from . import uae_calendar

SERVICES = {"Haircut": 120, "Blow-dry": 90, "Colour": 450, "Manicure": 110, "Pedicure": 140, "Facial": 320, "Keratin": 900}
STAFF = {"JLT": ["Maya", "Noor", "Sara"], "Dubai Marina": ["Lina", "Huda", "Rita"]}


_built: dict = {}


def build(end: date = None, seed: int = 11, customers: int = 1400):
    """The same day always gives the same bookings, so they're made once per day and copied for each demo."""
    end = end or date.today()
    key = (end, seed, customers)
    if key not in _built:
        _built.clear()
        _built[key] = _build(end, seed, customers)
    return [dict(r) for r in _built[key]]


def _build(end: date, seed: int, customers: int):
    rng = random.Random(seed)
    end = end or date.today()
    start = end - timedelta(days=450)
    people = [{"id": f"cust{i:05d}", "flake": rng.betavariate(1.2, 12), "home": rng.choice(list(STAFF)),
               "visits": 0, "missed": 0} for i in range(customers)]
    by_home = {b: [x for x in people if x["home"] == b] for b in STAFF}
    out = []
    d = start
    while d <= end + timedelta(days=21):
        f = uae_calendar.features(d)
        for branch, staff in STAFF.items():
            busy = 14 * (1.25 if f["weekend"] else 1) * (0.75 if f["ramadan"] else 1) * (1.5 if f["eid"] else 1)
            busy *= math.exp(0.10 * (d - start).days / 365)
            for _ in range(int(rng.gauss(busy, 2.5))):
                p = rng.choice(by_home[branch] if rng.random() < 0.85 else people)
                service = rng.choices(list(SERVICES), weights=[30, 18, 10, 16, 10, 9, 4])[0]
                hour = rng.choice([9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21])
                lead = 0 if rng.random() < 0.18 else min(60, int(rng.expovariate(1 / 8)) + 1)
                booked = datetime(d.year, d.month, d.day, hour) - timedelta(days=lead, hours=rng.randint(1, 8))
                # chance of not turning up
                z = math.log(0.06 / 0.94) + 3.0 * p["flake"] + 0.022 * lead + (0.55 if p["visits"] == 0 else 0)
                z += 0.45 * min(p["missed"], 3) - 0.05 * min(p["visits"], 10)
                z += {"Haircut": 0.15, "Blow-dry": 0.35, "Manicure": 0.25, "Keratin": -0.9, "Colour": -0.5}.get(service, 0)
                z += 0.35 if hour in (9, 21) else 0
                z += 0.6 if (f["ramadan"] and 13 <= hour <= 17) else 0
                z += -0.5 if lead == 0 else 0
                if rng.random() < 0.08 + 0.002 * lead:
                    status = "cancelled"
                elif d >= end:
                    status = "booked"
                else:
                    status = "no_show" if rng.random() < 1 / (1 + math.exp(-z)) else "completed"
                if status == "completed":
                    p["visits"] += 1
                elif status == "no_show":
                    p["missed"] += 1
                out.append({"start": datetime(d.year, d.month, d.day, hour, rng.choice([0, 30])), "booked": booked,
                            "status": status, "service": service, "staff": rng.choice(staff), "branch": branch,
                            "customer": p["id"], "price": float(SERVICES[service])})
        d += timedelta(days=1)
    return out
