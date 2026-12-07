"""Fifteen months of sample sales and reviews for a two-branch Dubai café, for demos.

Built-in story (so the insights have something real to find):
- busy winter, quiet summer, busier weekends, steady growth
- JLT had three weeks of delivery problems: more delivery complaints, fewer delivery orders
- Dubai Marina slipped in the last 6 weeks: slow-service complaints on weekends and lower weekend sales
- Ramadan moves sales from dine-in to delivery (iftar orders), Eid days are busy, and month-end paydays lift sales
Clearly labelled as sample data in the app, and removable with one click.
"""
import math
import random
from datetime import date, timedelta

from . import uae_calendar

BRANCHES = {"JLT": {"dine-in": 4200, "delivery": 2600}, "Dubai Marina": {"dine-in": 5200, "delivery": 3000}}
TICKET = {"dine-in": 85, "delivery": 62}

REVIEWS = {
    ("delivery", "negative"): ["el delivery ta2a5ar sa3a w el akl wesal bared", "order came 50 minutes late and cold",
                               "التوصيل متأخر جدا والأكل بارد", "delivery was late again, mob zain", "driver couldn't find the building, waited forever"],
    ("delivery", "positive"): ["delivery was fast and still hot", "el delivery sar3 w el akl 7ar, shukran", "التوصيل سريع"],
    ("service", "negative"): ["waited 30 minutes just to order, too slow", "el service ba6ee2 wayed fi el weekend",
                              "الخدمة بطيئة والانتظار طويل", "staff ignored us, slow service on friday night"],
    ("service", "positive"): ["el service wayed zain, mashkoreen", "quick service and friendly team", "خدمة ممتازة"],
    ("food", "negative"): ["the burger was dry", "el akl ma kan zain el marra hathi"],
    ("food", "positive"): ["best karak in dubai, mashallah", "wallah el akl 6ayeb, akeed barja3", "الأكل لذيذ جدا", "loved the shakshuka"],
    ("price", "negative"): ["el as3ar ghalya 7ag el kamiya", "too expensive for the portion"],
    ("price", "positive"): ["fair prices for dubai", "el si3r ma3gool"],
    ("staff", "positive"): ["staff were super nice, ya3teehum el 3afya", "الموظفين محترمين"],
    ("place", "positive"): ["7ilo el makan w nadheef", "nice place to work from"],
    ("general", "neutral"): ["3adi, mob ziyada", "ok mashi el 7al", "it was fine"],
}
BASELINE = [("food", "positive", 22), ("service", "positive", 12), ("staff", "positive", 8), ("place", "positive", 6),
            ("price", "positive", 5), ("delivery", "positive", 7), ("general", "neutral", 14), ("food", "negative", 6),
            ("price", "negative", 6), ("service", "negative", 6), ("delivery", "negative", 8)]


def build(end: date = None, seed: int = 7):
    """Returns (sales_rows, reviews_by_branch) where reviews are [(text, day, topic)]."""
    rng = random.Random(seed)
    end = end or (date.today() - timedelta(days=1))
    start = end - timedelta(days=454)                     # 15 months, so year-on-year comparisons work
    weeks = (end - start).days // 7
    monday = start + timedelta(days=(7 - start.weekday()) % 7)
    delivery_trouble = {monday + timedelta(weeks=w) for w in (int(weeks * 0.28), int(weeks * 0.55), int(weeks * 0.82))}
    marina_slip = end - timedelta(days=42)
    # two one-off days for the unusual-day detector: a big catering order at JLT, a kitchen problem at Marina
    one_offs = {(end - timedelta(days=19), "JLT"): 1.9, (end - timedelta(days=66), "Dubai Marina"): 0.35}

    sales, reviews = [], {b: [] for b in BRANCHES}
    pool = [(t, s) for t, s, w in BASELINE for _ in range(w)]
    d = start
    while d <= end:
        i = (d - start).days
        season = 1 + 0.13 * math.cos(2 * math.pi * (d.timetuple().tm_yday - 20) / 365)
        growth = math.exp(0.09 * i / 365)
        weekend = d.weekday() in (5, 6)
        cal = uae_calendar.features(d)
        wk_start = d - timedelta(days=d.weekday())
        for b, base in BRANCHES.items():
            trouble = b == "JLT" and any(ws <= d < ws + timedelta(days=7) for ws in delivery_trouble)
            slipping = b == "Dubai Marina" and d >= marina_slip
            service_complaint_day = slipping and rng.random() < (0.75 if weekend else 0.35)
            for ch, amount in base.items():
                v = amount * season * growth * rng.lognormvariate(0, 0.08)
                if weekend:
                    v *= 1.18 if ch == "dine-in" else 1.10
                if cal["ramadan"]:
                    v *= 0.72 if ch == "dine-in" else 1.25
                if cal["eid"]:
                    v *= 1.35
                if cal["payday"]:
                    v *= 1.07
                if trouble and ch == "delivery":
                    v *= 0.80
                if slipping:
                    v *= 0.93
                if service_complaint_day and ch == "dine-in":
                    v *= 0.84 if weekend else 0.92
                v *= one_offs.get((d, b), 1.0)
                sales.append({"day": d, "branch": b, "channel": ch, "amount": round(v, 2), "orders": max(1, round(v / TICKET[ch]))})
            n = sum(rng.random() < 0.45 for _ in range(2))
            day_reviews = [rng.choice(pool) for _ in range(n)]
            if trouble:
                day_reviews += [("delivery", "negative")] * ((rng.random() < 0.8) + (rng.random() < 0.5))
            if service_complaint_day:
                day_reviews += [("service", "negative")]
            if one_offs.get((d, b), 1) < 1:
                day_reviews += [("food", "negative")] * 2
            for topic, sentiment in day_reviews:
                reviews[b].append((rng.choice(REVIEWS[(topic, sentiment)]), d, topic))
        d += timedelta(days=1)
    return sales, reviews


MENU = {"Karak chai": (0.30, 6), "Chai latte": (0.14, 16), "Cheese paratha": (0.13, 12), "Zaatar manakish": (0.10, 14),
        "Chicken burger": (0.12, 32), "Saffron cake": (0.08, 22), "Mint lemonade": (0.07, 18), "Shakshuka": (0.06, 34)}


def products(sales_rows: list, seed: int = 7) -> list:
    """Splits the sample's daily sales into menu items, with two stories to find: mint lemonade takes off in the last
    5 weeks, and the burger drops at Dubai Marina (it lines up with the service complaints there)."""
    rng = random.Random(seed)
    last = max(r["day"] for r in sales_rows)
    daily = {}
    for r in sales_rows:
        daily[(r["day"], r["branch"])] = daily.get((r["day"], r["branch"]), 0.0) + r["amount"]
    out = []
    for (d, b), total in daily.items():
        recent = (last - d).days < 35
        w = {}
        for item, (share, _) in MENU.items():
            m = share * rng.uniform(0.85, 1.15)
            if item == "Mint lemonade" and recent:
                m *= 1.9
            if item == "Chicken burger" and recent and b == "Dubai Marina":
                m *= 0.55
            w[item] = m
        s = sum(w.values())
        for item, m in w.items():
            amount = total * m / s
            out.append({"day": d, "branch": b, "product": item, "amount": round(amount, 2), "quantity": round(amount / MENU[item][1])})
    return out
