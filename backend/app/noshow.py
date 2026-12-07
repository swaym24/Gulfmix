"""Appointments: who is likely not to turn up, and how many bookings are coming.

No-show model
- One row per past appointment that either happened (completed) or didn't (no-show). Cancellations are left out:
  the customer told you, so the slot could be refilled.
- Features are only what was known when the booking was made: how far ahead it was booked, weekday, hour,
  Ramadan, holidays, payday, service, staff, branch, price, and the customer's own history before that day
  (visits, no-shows, cancellations, days since their last visit, first visit or not).
- LightGBM classifier. Tested on the most recent 20% of appointments (a time split, never seen in training) and
  compared with two simple rules: everyone gets the average no-show rate, and "the customer's own past rate".
- Each upcoming booking gets a probability and the two biggest reasons (SHAP values from LightGBM itself).

The same code runs in the Colab notebook on a public dataset of 110,000 medical appointments.
"""
import hashlib
import math
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from typing import Optional

import numpy as np

from . import uae_calendar

MIN_PAST = 300
MIN_NOSHOW = 20
FEATURES = ["lead_days", "same_day", "dow", "hour", "month", "weekend", "ramadan", "holiday", "payday",
            "service", "staff", "branch", "price", "prev_visits", "prev_noshows", "prev_cancels",
            "prev_noshow_rate", "days_since_last", "first_visit", "day_load"]
CATEGORICAL = ["service", "staff", "branch"]
REASON = {
    "lead_days": ("booked {v:.0f} days ahead", "booked {v:.0f} days ahead"),
    "same_day": ("booked the same day", "booked the same day"),
    "dow": ("the day of the week", "the day of the week"), "hour": ("the time of day", "the time of day"),
    "month": ("the time of year", "the time of year"), "weekend": ("a weekend slot", "a weekend slot"),
    "ramadan": ("during Ramadan", "during Ramadan"), "holiday": ("a public holiday", "a public holiday"),
    "payday": ("near payday", "near payday"), "service": ("the service booked", "the service booked"),
    "staff": ("who it's booked with", "who it's booked with"), "branch": ("the branch", "the branch"),
    "price": ("the service price", "the service price"),
    "prev_visits": ("{v:.0f} visits before", "{v:.0f} visits before"),
    "prev_noshows": ("missed {v:.0f} before", "never missed before"),
    "prev_cancels": ("cancelled {v:.0f} before", "cancelled {v:.0f} before"),
    "prev_noshow_rate": ("often misses", "usually turns up"),
    "days_since_last": ("long time since last visit", "came recently"),
    "first_visit": ("first visit", "a returning customer"), "day_load": ("a busy day", "a quiet day"),
}


def customer_key(text: str) -> str:
    """Phone numbers, emails and names are hashed: GulfMix never stores who the customer is, only that it's the same one."""
    t = "".join(ch for ch in str(text).lower() if ch.isalnum() or ch == "@")
    return hashlib.sha256(t.encode()).hexdigest()[:16] if t else ""


def _codes(values):
    return {v: i for i, v in enumerate(sorted({x for x in values if x}))}


def build(bookings: list, today: Optional[date] = None):
    """bookings: [{start: datetime, booked: datetime|None, status, service, staff, branch, customer, price}].
    Returns rows (features in FEATURES order), labels (1 no-show, 0 completed, None otherwise) and the bookings in order."""
    today = today or date.today()
    bs = sorted(bookings, key=lambda b: b["start"])
    maps = {c: _codes(b[c] for b in bs) for c in CATEGORICAL}
    # how busy the day is, counting every booking made (whether it's later cancelled isn't known in advance)
    load = Counter((b["start"].date(), b["branch"]) for b in bs)
    hist = defaultdict(lambda: {"visits": 0, "noshows": 0, "cancels": 0, "last": None})
    has_times = any(b["start"].hour or b["start"].minute for b in bs)
    X, y, out = [], [], []
    for b in bs:
        d = b["start"].date()
        f = uae_calendar.features(d)
        h = hist[b["customer"]] if b["customer"] else {"visits": 0, "noshows": 0, "cancels": 0, "last": None}
        seen = h["visits"] + h["noshows"]
        lead = (b["start"] - b["booked"]).total_seconds() / 86400 if b.get("booked") else np.nan
        if lead == lead:
            lead = max(0.0, lead)               # date-only appointments booked the same morning come out slightly negative
        X.append([
            lead if lead == lead else np.nan, float(lead == lead and lead < 1), f["dow"],
            b["start"].hour + b["start"].minute / 60 if has_times else np.nan, f["month"], f["weekend"], f["ramadan"],
            f["holiday"], f["payday"],
            maps["service"].get(b["service"], np.nan), maps["staff"].get(b["staff"], np.nan), maps["branch"].get(b["branch"], np.nan),
            b["price"] if b.get("price") is not None else np.nan,
            h["visits"], h["noshows"], h["cancels"], (h["noshows"] + 0.5) / (seen + 5) if b["customer"] else np.nan,
            (d - h["last"]).days if h["last"] else np.nan, float(b["customer"] != "" and seen == 0),
            load[(d, b["branch"])],
        ])
        past = d < today
        y.append(1 if past and b["status"] == "no_show" else 0 if past and b["status"] == "completed" else None)
        out.append(b)
        if b["customer"] and past:              # history only grows with appointments that are over
            if b["status"] == "completed":
                h["visits"] += 1; h["last"] = d
            elif b["status"] == "no_show":
                h["noshows"] += 1
            elif b["status"] == "cancelled":
                h["cancels"] += 1
    return np.array(X, float), y, out, maps


def _train(X, y, seed=7):
    import lightgbm as lgb
    pos = max(1, int(sum(y)))
    # small trees and big leaves: no-show data is noisy, and simpler models held up better on unseen months
    params = dict(objective="binary", learning_rate=0.03, num_leaves=4, min_data_in_leaf=max(20, min(80, pos // 4)),
                  feature_fraction=0.85, bagging_fraction=0.85, bagging_freq=1, lambda_l2=5.0, verbose=-1, num_threads=1, seed=seed)
    cats = [FEATURES.index(c) for c in CATEGORICAL]
    rounds = 400
    return lgb.train(params, lgb.Dataset(X, np.array(y), categorical_feature=cats, free_raw_data=False), num_boost_round=rounds)


def auc(y, p):
    y, p = np.asarray(y), np.asarray(p)
    pos, neg = p[y == 1], p[y == 0]
    if not len(pos) or not len(neg):
        return None
    ranks = np.argsort(np.argsort(np.concatenate([pos, neg]))) + 1
    return float((ranks[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def average_precision(y, p):
    order = np.argsort(-np.asarray(p))
    y = np.asarray(y)[order]
    hits = np.cumsum(y)
    return float((hits / np.arange(1, len(y) + 1))[y == 1].mean()) if y.sum() else None


def evaluate(X, y, frac=0.2):
    """Time split: train on older appointments, test on the newest `frac`."""
    idx = [i for i, v in enumerate(y) if v is not None]
    cut = int(len(idx) * (1 - frac))
    tr, te = idx[:cut], idx[cut:]
    ytr, yte = [y[i] for i in tr], np.array([y[i] for i in te])
    m = _train(X[tr], ytr)
    p = m.predict(X[te])
    rate = float(np.mean(ytr))
    own = X[te][:, FEATURES.index("prev_noshow_rate")]
    own = np.where(np.isnan(own), rate, own)
    top = np.argsort(-p)[: max(1, len(p) // 10)]
    return {
        "tested": len(te), "test_noshow_rate": round(float(yte.mean()) * 100, 1),
        "auc": round(auc(yte, p), 3) if auc(yte, p) is not None else None,
        "auc_own_rate_rule": round(auc(yte, own), 3) if auc(yte, own) is not None else None,
        "average_precision": round(average_precision(yte, p), 3) if yte.sum() else None,
        "brier": round(float(np.mean((p - yte) ** 2)), 4), "brier_average_rule": round(float(np.mean((rate - yte) ** 2)), 4),
        "top10_noshow_rate": round(float(yte[top].mean()) * 100, 1),
        "lift_top10": round(float(yte[top].mean() / yte.mean()), 1) if yte.mean() else None,
    }, m


def _reasons(contrib_row, x_row, k=2):
    order = np.argsort(-contrib_row[:-1])                       # biggest pushes towards a no-show
    out = []
    for j in order:
        if contrib_row[j] <= 0 or len(out) == k:
            break
        name = FEATURES[j]
        up, _ = REASON[name]
        v = x_row[j]
        if name in ("prev_noshows", "prev_cancels", "prev_visits", "lead_days") and (v != v or v < 1):
            continue
        if name in ("prev_noshow_rate", "prev_noshows"):         # one reason about their history, with the count
            missed = x_row[FEATURES.index("prev_noshows")]
            text = f"missed {missed:.0f} before" if missed >= 1 else None
            if not text or text in out:
                continue
            out.append(text)
            continue
        out.append(up.format(v=v if v == v else 0))
    return out


def analyse(bookings: list, today: Optional[date] = None, horizon_days: int = 14) -> dict:
    today = today or date.today()
    if not bookings:
        return {"available": False, "reason": "No appointments yet."}
    X, y, bs, _ = build(bookings, today)
    labelled = [v for v in y if v is not None]
    n_no = int(sum(labelled))
    if len(labelled) < MIN_PAST or n_no < MIN_NOSHOW:
        return {"available": False, "reason": f"The no-show model needs {MIN_PAST} past appointments with at least {MIN_NOSHOW} no-shows "
                                                 f"(you have {len(labelled)} and {n_no})."}
    try:
        metrics, _ = evaluate(X, y)
    except ImportError:
        return {"available": False, "reason": "The machine-learning library isn't installed on this server."}
    idx = [i for i, v in enumerate(y) if v is not None]
    model = _train(X[idx], [y[i] for i in idx])
    imp = model.feature_importance("gain")
    drivers, seen = [], set()
    for j in np.argsort(-imp):
        label = REASON[FEATURES[j]][0].replace(" {v:.0f}", "").replace("{v:.0f} ", "")
        if imp[j] > 0 and label not in seen:
            seen.add(label); drivers.append(label)
        if len(drivers) == 5:
            break

    up = [i for i, b in enumerate(bs) if today <= b["start"].date() < today + timedelta(days=horizon_days) and b["status"] == "booked"]
    upcoming = []
    if up:
        p = model.predict(X[up])
        contrib = model.predict(X[up], pred_contrib=True)
        base = float(np.mean(labelled))
        for k, i in enumerate(up):
            b = bs[i]
            upcoming.append({"start": b["start"].isoformat(timespec="minutes"), "service": b["service"], "staff": b["staff"],
                             "branch": b["branch"], "price": b.get("price"), "risk": round(float(p[k]) * 100, 1),
                             "level": "high" if p[k] >= max(0.25, 2 * base) else "medium" if p[k] >= 1.3 * base else "low",
                             "reasons": _reasons(contrib[k], X[up][k])})
        upcoming.sort(key=lambda r: -r["risk"])
    expected_noshows = round(sum(r["risk"] for r in upcoming) / 100, 1)
    return {"available": True, "trained_on": len(idx), "noshow_rate": round(float(np.mean(labelled)) * 100, 1),
            "metrics": metrics, "drivers": drivers, "upcoming": upcoming[:40], "upcoming_total": len(upcoming),
            "expected_noshows": expected_noshows, "horizon_days": horizon_days}


def summary(bookings: list, today: Optional[date] = None) -> dict:
    """Counts for the dashboard: last 30 days vs the 30 before, weekly series, per service and staff."""
    today = today or date.today()
    past = [b for b in bookings if b["start"].date() < today]
    def window(a, b):
        sel = [x for x in past if today - timedelta(days=a) <= x["start"].date() < today - timedelta(days=b)]
        c = Counter(x["status"] for x in sel)
        total = len(sel)
        kept = c["completed"] + c["no_show"]
        return {"booked": total, "completed": c["completed"], "no_show": c["no_show"], "cancelled": c["cancelled"],
                "noshow_rate": round(c["no_show"] / kept * 100, 1) if kept else None,
                "cancel_rate": round(c["cancelled"] / total * 100, 1) if total else None,
                "lost": round(sum((x.get("price") or 0) for x in sel if x["status"] == "no_show"), 2)}
    weeks = defaultdict(Counter)
    for b in past:
        d = b["start"].date()
        weeks[d - timedelta(days=d.weekday())][b["status"]] += 1
    series = [{"week": w.isoformat(), "completed": c["completed"], "no_show": c["no_show"], "cancelled": c["cancelled"]}
              for w, c in sorted(weeks.items())]
    def by(field):
        g = defaultdict(Counter)
        for b in past:
            if b[field]:
                g[b[field]][b["status"]] += 1
        rows = [{"name": k, "appointments": sum(c.values()), "noshow_rate": round(c["no_show"] / max(1, c["completed"] + c["no_show"]) * 100, 1)}
                for k, c in g.items() if sum(c.values()) >= 20]
        return sorted(rows, key=lambda r: -r["noshow_rate"])[:8]
    upcoming = [b for b in bookings if b["start"].date() >= today and b["status"] == "booked"]
    return {"last_30": window(30, 0), "before": window(60, 30), "series": series, "by_service": by("service"),
            "by_staff": by("staff"), "upcoming_14": sum(b["start"].date() < today + timedelta(days=14) for b in upcoming),
            "first_day": min(b["start"] for b in bookings).date().isoformat() if bookings else None,
            "has_prices": any(b.get("price") for b in bookings), "has_times": any(b["start"].hour for b in bookings)}


def bookings_forecast(bookings: list, today: Optional[date] = None) -> dict:
    """Weekly appointments kept (completed + no-shows, i.e. not cancelled): the trend and the next 12 weeks."""
    from . import sales
    today = today or date.today()
    weeks = Counter()
    for b in bookings:
        d = b["start"].date()
        if d < today and b["status"] != "cancelled":
            weeks[d - timedelta(days=d.weekday())] += 1
    ws = sorted(weeks)
    complete = [w for w in ws if w + timedelta(days=7) <= today and w != ws[0]]
    if len(complete) < 3:
        return {"available": False, "reason": "Needs at least 3 full weeks of appointments."}
    y = [weeks[w] for w in complete]
    p = sales.pace(y, complete)
    fc = sales._forecast(y, complete)
    return {"available": True, "pace": {k: p.get(k) for k in ("growth_per_month", "basis", "confidence", "next_month", "next_3_months")},
            "weekly": [{"week": f["week"], "count": round(f["amount"], 1)} for f in (fc.get("weekly") or [])[:12]] if fc.get("available") else [],
            "next_12_weeks": round(sum(f["amount"] for f in (fc.get("weekly") or [])[:12]), 0) if fc.get("available") else None}
