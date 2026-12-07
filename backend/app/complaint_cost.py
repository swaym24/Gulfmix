"""How much does each kind of complaint cost in sales?

A regression on daily sales per branch:

    log(sales) = branch level + branch trend + branch x day-of-week + season + Ramadan, Eid, holidays, payday
                 + sum over topics of  b_topic * share of the last 7 days' reviews that complain about the topic

The branch and calendar terms soak up "busy branches get more reviews" and "Ramadan is slow and also has
more delivery complaints". What's left is how sales move when complaints about one topic go up, compared
with the same branch on comparable days.

Uncertainty comes from a moving-block bootstrap (14-day blocks, so a bad fortnight stays together).
A topic counts as a clear cost only when (1) its range is below zero at a Bonferroni-corrected level (several topics
are tested at once), (2) most of the variation in its complaint share is real rather than counting noise from having
few reviews (reliability >= 0.3; the estimate is also corrected for that noise), and (3) adding complaints makes
later, unseen days easier to predict. Tested on simulated businesses where the truth is known: with no real effect,
a topic is flagged 0-6% of the time. With one or two reviews a day the effect usually can't be measured, and the
website says so instead of showing a number.
We also check out of sample: does knowing complaints make later days easier to predict?
This shows association, not proof of cause; the website says so.
"""
from collections import Counter, defaultdict
from datetime import timedelta
from typing import Optional

import numpy as np

from . import uae_calendar

MIN_DAYS = 90
MIN_NEGATIVE = 30
MIN_TOPIC_NEGATIVE = 10
WINDOW = 7
BLOCK = 14
HARMONICS = 2
FAMILY_ALPHA = 0.05            # chance that a business with no real complaint cost is shown one anyway
LABEL = {"food": "Food", "delivery": "Delivery", "price": "Price", "staff": "Staff", "service": "Service",
         "app": "App", "network": "Network", "cleanliness": "Cleanliness", "waiting time": "Waiting time", "other": "Other"}


def build(sales: list, reviews: list):
    """Design matrix: one row per branch and day with sales."""
    use_branches = len({s["branch"] for s in sales if s["branch"]}) > 1 and any(r["branch"] for r in reviews)
    key = (lambda x: x["branch"] or "") if use_branches else (lambda x: "")
    amount = defaultdict(float)
    for s in sales:
        amount[(key(s), s["day"])] += s["amount"]
    branches = sorted({b for b, _ in amount})
    days = sorted({d for _, d in amount})
    neg_total = Counter(r["topic"] or "other" for r in reviews if r["sentiment"] == "negative" and r.get("day"))
    topics = [t for t, c in neg_total.most_common() if c >= MIN_TOPIC_NEGATIVE and t != "other"][:6]
    n, neg = defaultdict(int), defaultdict(Counter)
    for r in reviews:
        if not r.get("day"):
            continue
        n[(key(r), r["day"])] += 1
        if r["sentiment"] == "negative":
            neg[(key(r), r["day"])][r["topic"] or "other"] += 1

    cal = {d: uae_calendar.features(d) for d in days}
    t0 = days[0] if days else None
    X, y, day_index, recent, counts = [], [], [], [], []
    last = days[-1] if days else None
    for b in branches:
        for i, d in enumerate(days):
            a = amount.get((b, d))
            if not a or a <= 0:
                continue
            window = [d - timedelta(days=k) for k in range(WINDOW)]
            total = sum(n[(b, x)] for x in window)
            share = [sum(neg[(b, x)][t] for x in window) / total if total else 0.0 for t in topics]
            f = cal[d]
            doy = 2 * np.pi * d.timetuple().tm_yday / 365.25
            years = (d - t0).days / 365.25
            bvec = [1.0 if b == bb else 0.0 for bb in branches]
            dow = [1.0 if (b == bb and f["dow"] == k) else 0.0 for bb in branches for k in range(1, 7)]
            season = [g(h * doy) for h in range(1, HARMONICS + 1) for g in (np.sin, np.cos)]
            X.append(bvec + [v * years for v in bvec] + dow +
                     season + [f["ramadan"], f["eid"], f["holiday"], f["payday"]] + share)
            y.append(np.log(a)); day_index.append(i); counts.append(total)
            if (last - d).days < 56:
                recent.append(share)
    return (np.asarray(X, float), np.asarray(y), np.asarray(day_index), days, branches, topics,
            sum(neg_total.values()), np.mean(recent, axis=0) if recent else np.zeros(len(topics)), np.asarray(counts, float))


MIN_RELIABILITY = 0.3          # below this, a topic's complaint level is mostly counting noise: no cost is shown


def _reliability(X, counts, n_controls, k):
    """Share of each complaint measure's variation (after the branch, trend, season and calendar terms and the other
    topics) that isn't counting noise. A share from n reviews has binomial noise p(1-p)/n."""
    out = []
    for j in range(k):
        col = n_controls + j
        others = [c for c in range(X.shape[1]) if c != col]
        A = X[:, others]
        resid = X[:, col] - A @ _fit(A, X[:, col])
        p = X[:, col]
        noise = np.mean(np.where(counts > 0, p * (1 - p) / np.maximum(counts, 1), 0.0))
        var = float(np.var(resid))
        out.append((var - noise) / var if var > 0 else 1.0)
    return out


def _fit(X, y, ridge=1e-4):
    return np.linalg.solve(X.T @ X + ridge * np.eye(X.shape[1]), X.T @ y)


def estimate(sales: list, reviews: list, annual_sales: Optional[float] = None, seed: int = 0, n_boot: int = 500) -> dict:
    X, y, day_index, days, branches, topics, n_neg, recent_share, counts = build(sales, reviews)
    if len(days) < MIN_DAYS or n_neg < MIN_NEGATIVE or not topics:
        need = []
        if len(days) < MIN_DAYS:
            need.append(f"about {MIN_DAYS // 30} months of daily sales (you have {len(days)} days)")
        if n_neg < MIN_NEGATIVE:
            need.append(f"{MIN_NEGATIVE} negative reviews with dates (you have {n_neg})")
        return {"available": False, "reason": "Needs " + " and ".join(need or [f"{MIN_TOPIC_NEGATIVE} complaints about one topic"]) + "."}

    k = len(topics)
    n_controls = X.shape[1] - k
    beta = _fit(X, y)

    # moving-block bootstrap over days
    rng = np.random.default_rng(seed)
    by_day = defaultdict(list)
    for i, d in enumerate(day_index):
        by_day[d].append(i)
    D = len(days)
    boots = []
    for _ in range(n_boot):
        starts = rng.integers(0, max(1, D - BLOCK + 1), size=D // BLOCK + 1)
        idx = [i for s in starts for j in range(BLOCK) if s + j < D for i in by_day[s + j]]
        try:
            boots.append(_fit(X[idx], y[idx]))
        except np.linalg.LinAlgError:
            continue
    boots = np.array(boots)

    # out of sample: train on the first 75% of days, predict the rest with and without complaints
    cut = int(D * 0.75)
    tr, te = day_index < cut, day_index >= cut
    b_full, b_base = _fit(X[tr], y[tr]), _fit(X[tr][:, :n_controls], y[tr])
    actual = np.exp(y[te])
    err = lambda pred: float(np.mean(np.abs(actual - np.exp(pred)) / actual) * 100)
    validation = {"days_tested": int(D - cut), "error_with_complaints": round(err(X[te] @ b_full), 1),
                  "error_without": round(err(X[te][:, :n_controls] @ b_base), 1)}

    reliability = _reliability(X, counts, n_controls, k)
    # a cost is only shown when complaints actually help predict later sales (out of sample), so a number on screen
    # never comes from a model that is fitting noise
    helps = validation["error_with_complaints"] < validation["error_without"]
    pct = lambda c: (np.exp(0.10 * c) - 1) * 100                       # 10 more points of complaints
    effects = []
    for j, t in enumerate(topics):
        # a complaint share from a few reviews is partly counting noise, which shrinks the estimate towards zero:
        # scale it back by how much of the share's variation is real (doesn't change which topics are "clear")
        rel = max(MIN_RELIABILITY, reliability[j])
        coef = float(beta[n_controls + j]) / rel
        dist = (boots[:, n_controls + j] if len(boots) else np.array([beta[n_controls + j]])) / rel
        lo, hi = np.percentile(dist, [5, 95])                           # shown: the 90% range
        # "clear" is stricter: up to 6 topics are tested at once, so each must clear a 10%/k bar (Bonferroni),
        # or one of them would look "clear" by luck in about 1 business in 3
        strict_hi = np.percentile(dist, 100 * (1 - FAMILY_ALPHA / k))
        measurable = reliability[j] >= MIN_RELIABILITY and helps
        cost = bool(strict_hi < 0) and measurable
        cost_pct = (np.exp(coef * recent_share[j]) - 1) * 100            # vs having none of these complaints
        effects.append({
            "topic": t, "label": LABEL.get(t, t.title()), "coef": round(coef, 4),
            "per_10_points": round(float(pct(coef)), 1), "low_pct": round(float(pct(lo)), 1), "high_pct": round(float(pct(hi)), 1),
            "clear": bool(cost), "measurable": bool(measurable), "recent_share": round(float(recent_share[j]) * 100, 1),
            "reliability": round(float(max(0.0, reliability[j])), 2),
            "cost_pct": round(float(cost_pct), 1),
            "cost_per_year": round(float(-cost_pct / 100 * annual_sales), 2) if annual_sales and cost else None,
        })
    effects.sort(key=lambda e: (not e["clear"], e["per_10_points"]))
    per_day = float(np.mean(counts)) / max(1, WINDOW)
    measurable_any = any(e["measurable"] for e in effects)
    why = None
    if not measurable_any:
        why = (f"Not measurable yet. With about {per_day:.1f} reviews a day{' per branch' if len(branches) > 1 else ''}, the share of "
               "complaints about each topic is mostly chance (which reviews happened to come in), and knowing it didn't help "
               "predict your sales on days the model hadn't seen. GulfMix shows a cost only when it can measure one reliably: "
               "usually from about 5 reviews a day, or with more months of reviews.")
    return {"available": True, "days": D, "branches": len(branches), "negative_reviews": n_neg,
            "effects": effects, "validation": validation, "annual_sales": round(float(annual_sales), 2) if annual_sales else None,
            "window_days": WINDOW, "measurable": measurable_any, "why": why, "reviews_per_day": round(per_day, 1)}
