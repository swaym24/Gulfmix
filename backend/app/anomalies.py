"""Unusual days: sales far from what the model expected for that day.

1. A LightGBM model learns a normal day from the calendar (weekday, payday, Ramadan, Eid, holidays, season),
   the same day last year and a time index.
2. Each day is predicted by a model that never saw it: the history is cut into 6 blocks of time and every block
   is predicted by a model trained on the other 5 (out-of-fold predictions).
3. The gap between actual and expected, on a log scale, is turned into a robust z-score (median and MAD, so the
   unusual days themselves don't hide each other). |z| >= 3 and at least 15% off counts as unusual.
4. For each unusual day GulfMix lists what else was going on: a holiday, complaints that day, which branch moved.

Checked in the notebook by planting fake spikes and drops in real sales data and counting how many are found.
"""
import math
from collections import Counter, defaultdict
from datetime import date, timedelta

import numpy as np

from . import uae_calendar

MIN_DAYS = 120
FOLDS = 6
Z = 3.5        # tested on simulated sales with planted unusual days: fewer false alerts than 3.0, more found than 4.0
MIN_GAP = 0.15
FEATURES = ["dow", "weekend", "month", "dom", "payday", "days_to_month_end", "ramadan", "ramadan_day", "eid", "holiday",
            "national_day", "season_sin", "season_cos", "last_year", "t"]
HOLIDAY_NAMES = {"eid": "Eid", "ramadan": "Ramadan", "national_day": "National Day", "holiday": "a public holiday"}


def _features(days, logy):
    lmap = dict(zip(days, logy))
    t0 = days[0]
    rows = []
    for d in days:
        f = uae_calendar.features(d)
        doy = d.timetuple().tm_yday / 365.25
        # same weekday last year, as the median of three weeks: one odd day last year shouldn't make this year's
        # same day look unusual
        ly = [lmap[x] for x in (d - timedelta(days=371), d - timedelta(days=364), d - timedelta(days=357)) if x in lmap]
        f.update(season_sin=math.sin(2 * math.pi * doy), season_cos=math.cos(2 * math.pi * doy),
                 last_year=float(np.median(ly)) if ly else np.nan, t=(d - t0).days)
        rows.append([f[k] for k in FEATURES])
    return np.array(rows, float)


def _train(X, y):
    import lightgbm as lgb
    params = dict(objective="huber", alpha=0.3, learning_rate=0.05, num_leaves=15, min_data_in_leaf=12,
                  lambda_l2=1.0, verbose=-1, num_threads=1, seed=7)
    return lgb.train(params, lgb.Dataset(X, y), num_boost_round=250)


def expected(daily: dict):
    """Out-of-fold expected log sales for every day. Returns (days, log actual, log expected)."""
    days = sorted(d for d, v in daily.items() if v > 0)
    logy = np.log(np.array([daily[d] for d in days]))
    X = _features(days, logy)
    pred = np.zeros(len(days))
    edges = np.linspace(0, len(days), FOLDS + 1).astype(int)
    for f in range(FOLDS):
        te = np.zeros(len(days), bool); te[edges[f]:edges[f + 1]] = True
        pred[te] = _train(X[~te], logy[~te]).predict(X[te])
    return days, logy, pred


LOCAL = 14   # days either side used to follow slow changes in level that the model missed


def score(logy, pred):
    """Robust z-score of each day against the model, after removing slow drifts the out-of-fold model can't see
    (a new branch, a slow month): the median miss of the 4 weeks around the day, not counting the day itself."""
    r = logy - pred
    n = len(r)
    local = np.array([np.median(np.r_[r[max(0, i - LOCAL):i], r[i + 1:i + 1 + LOCAL]]) if n > 1 else 0.0 for i in range(n)])
    rr = r - local
    mad = np.median(np.abs(rr - np.median(rr))) * 1.4826 or 1e-9
    return (rr - np.median(rr)) / mad, np.expm1(rr - np.median(rr)), local


def find(sales: list, reviews: list, recent_days: int = 120, limit: int = 8) -> dict:
    daily, by_branch = defaultdict(float), defaultdict(lambda: defaultdict(float))
    for s in sales:
        daily[s["day"]] += s["amount"]
        by_branch[s["day"]][s["branch"] or ""] += s["amount"]
    if len(daily) < MIN_DAYS:
        return {"available": False, "reason": f"Needs about 4 months of daily sales (you have {len(daily)} days)."}
    try:
        days, logy, pred = expected(daily)
    except ImportError:
        return {"available": False, "reason": "The machine-learning library isn't installed on this server."}
    z, gap, local = score(logy, pred)
    typical_error = float(np.median(np.abs(np.expm1(logy - pred))) * 100)

    neg = defaultdict(Counter)
    for r in reviews:
        if r.get("day") and r["sentiment"] == "negative":
            neg[r["day"]][r["topic"] or "other"] += 1
    branches = sorted({b for v in by_branch.values() for b in v if b})

    def usual_share(d, b):
        same = [d - timedelta(days=7 * k) for k in range(1, 9)]
        vals = [by_branch[x][b] / daily[x] for x in same if daily.get(x)]
        return float(np.median(vals)) if vals else None

    last = days[-1]
    flagged = []
    for i, d in enumerate(days):
        if abs(z[i]) < Z or abs(gap[i]) < MIN_GAP:
            continue
        f = uae_calendar.features(d)
        why = [HOLIDAY_NAMES[k] for k in ("eid", "national_day", "ramadan", "holiday") if f[k]][:1]
        near = Counter()
        for k in (-1, 0, 1):
            near.update(neg.get(d + timedelta(days=k), {}))
        if near:
            t, c = near.most_common(1)[0]
            why.append(f"{c} {t} complaint{'s' if c > 1 else ''} around that day")
        if len(branches) > 1:
            moves = []
            for b in branches:
                u = usual_share(d, b)
                if u:
                    moves.append((by_branch[d][b] / daily[d] - u, b))
            if moves:
                m, b = max(moves) if gap[i] > 0 else min(moves)       # the branch whose share moved the same way
                if abs(m) > 0.05:
                    why.append(f"mostly at {b}")
        if i == 0 or i == len(days) - 1:
            why.append("it's the first or latest day in your data: if that day's sales weren't all entered yet, that explains it")
        flagged.append({"day": d.isoformat(), "actual_amount": round(float(np.exp(logy[i])), 2),
                        "expected_amount": round(float(np.exp(pred[i] + local[i])), 2),
                        "gap_pct": round(float(gap[i]) * 100, 1), "z": round(float(z[i]), 1),
                        "direction": "high" if gap[i] > 0 else "low", "reasons": why,
                        # holidays that happen once a year can't be learned from one year of data: they're explained, not mysterious
                        "explained": any(f[k] for k in ("eid", "national_day", "holiday"))})
    recent = [x for x in flagged if (last - date.fromisoformat(x["day"])).days < recent_days]
    recent.sort(key=lambda x: x["day"], reverse=True)
    return {"available": True, "days_checked": len(days), "unusual_total": sum(not x["explained"] for x in flagged),
            "explained_total": sum(x["explained"] for x in flagged),
            "typical_error": round(typical_error, 1), "recent": recent[:limit], "recent_days": recent_days,
            "all": sorted(flagged, key=lambda x: x["day"], reverse=True)[:300],
            "rule": f"at least {int(MIN_GAP * 100)}% off and {Z} robust standard deviations from what the model expected"}
