"""Machine-learning sales forecast for one business (LightGBM), trained on its own daily sales.

How it works
1. Long-term growth comes from the year-on-year statistics in sales.py (trees can't extend a trend into the future).
2. LightGBM learns everything around that trend, day by day: weekday, payday, Ramadan, Eid, National Day and other
   holidays, time of year, the same day last year and the share of recent negative reviews.
3. Quantile models (10th, 50th and 90th percentile) give a likely range, not just one number.
4. Before it's used, the model is tested on the business's last 8 weeks it hasn't seen (a backtest) and compared with
   the simple method. GulfMix shows the ML forecast only when it is more accurate, and says by how much.
"""
import hashlib
import math
from collections import defaultdict
from datetime import date, timedelta

import numpy as np

from . import uae_calendar

MIN_DAYS = 120          # less than this: not enough to learn weekly and holiday patterns
TEST_WEEKS = 8
FEATURES = ["dow", "weekend", "month", "dom", "payday", "days_to_month_end", "ramadan", "ramadan_day", "eid", "holiday",
            "national_day", "season_sin", "season_cos", "season_sin2", "season_cos2", "last_year", "complaints"]
_cache: dict = {}


def _daily(sales: list) -> dict:
    d = defaultdict(float)
    for s in sales:
        d[s["day"]] += s["amount"]
    return dict(d)


def _complaints_by_day(reviews: list) -> dict:
    """Share of negative reviews in the 28 days before each date (what the business would have known then)."""
    by = defaultdict(lambda: [0, 0])
    for r in reviews:
        by[r["day"]][0] += 1
        by[r["day"]][1] += r["sentiment"] == "negative"
    return by


def _neg_share(by, d, window=28):
    n = neg = 0
    for k in range(1, window + 1):
        x = by.get(d - timedelta(days=k))
        if x:
            n += x[0]; neg += x[1]
    return neg / n if n >= 3 else np.nan


def _row(d: date, last_year, complaints) -> list:
    f = uae_calendar.features(d)
    doy = d.timetuple().tm_yday / 365.25
    f.update(season_sin=math.sin(2 * math.pi * doy), season_cos=math.cos(2 * math.pi * doy),
             season_sin2=math.sin(4 * math.pi * doy), season_cos2=math.cos(4 * math.pi * doy),
             last_year=last_year, complaints=complaints)
    return [f[k] for k in FEATURES]


def _trend(days, logy, growth_per_year):
    """log(sales) = level + growth * t. Growth comes from year-on-year statistics; level is fitted here."""
    t0 = days[0]
    t = np.array([(d - t0).days for d in days], dtype=float)
    g = math.log1p(growth_per_year / 100) / 365.25
    level = float(np.median(logy - g * t))
    return t0, level, g


def _fit(X, y, alpha=None, seed=7):
    """LightGBM's own training API (no scikit-learn needed, so the server stays small)."""
    import lightgbm as lgb
    params = dict(learning_rate=0.04, num_leaves=15, min_data_in_leaf=10, bagging_fraction=0.9, bagging_freq=1,
                  feature_fraction=0.9, lambda_l2=1.0, seed=seed, verbose=-1, num_threads=1,
                  objective="quantile" if alpha is not None else "regression")
    if alpha is not None:
        params["alpha"] = alpha
    return lgb.train(params, lgb.Dataset(X, y, free_raw_data=True), num_boost_round=300)


def _prepare(daily, by_reviews, days, logy_map):
    X = []
    for d in days:
        ly = logy_map.get(d - timedelta(days=364), np.nan)
        X.append(_row(d, ly, _neg_share(by_reviews, d)))
    return np.array(X, dtype=float)


def fit_predict(daily: dict, by_reviews, growth_per_year: float, future: list, quantiles=(0.1, 0.5, 0.9)) -> dict:
    """Train on `daily` ({date: sales}) and predict each date in `future`. Returns {quantile: array of sales}.

    Used by the website and by the Colab notebook's backtests, so both run exactly the same model.
    Future dates more than a year ahead use the model's own forecast as "the same day last year".
    """
    days = sorted(d for d, v in daily.items() if v > 0)
    logy_map = {d: math.log1p(daily[d]) for d in days}
    logy = np.array([logy_map[d] for d in days])
    t0, level, g = _trend(days, logy, growth_per_year)
    X = _prepare(daily, by_reviews, days, logy_map)
    resid = logy - np.array([level + g * (d - t0).days for d in days])
    models = {q: _fit(X, resid, alpha=q) for q in quantiles}
    complaints_now = _neg_share(by_reviews, days[-1] + timedelta(days=1))
    g2 = g * 0.8
    fut_map, preds = dict(logy_map), {q: np.zeros(len(future)) for q in quantiles}
    order = sorted(range(len(future)), key=lambda i: future[i])
    for year in range(0, 3):
        idx = [i for i in order if 364 * year < (future[i] - days[-1]).days <= 364 * (year + 1)]
        if not idx:
            continue
        rows = np.array([_row(future[i], fut_map.get(future[i] - timedelta(days=364), np.nan), complaints_now) for i in idx], dtype=float)
        ahead = np.array([(future[i] - days[-1]).days for i in idx], dtype=float)
        base = level + g * np.array([(future[i] - t0).days for i in idx], dtype=float) + np.where(ahead > 364, (g2 - g) * (ahead - 364), 0.0)
        for q, m in models.items():
            preds[q][idx] = m.predict(rows) + base
        for i in idx:
            fut_map[future[i]] = preds[quantiles[len(quantiles) // 2]][i]
    return {"models": models, "pred": {q: np.expm1(v) for q, v in preds.items()}, "log_pred": preds}


def forecast(sales: list, reviews: list, growth_per_year: float, last_week_start: date, growth_for_test=None) -> dict:
    """Returns {} when there isn't enough daily data, otherwise the ML forecast with its tested accuracy."""
    daily = {d: v for d, v in _daily(sales).items() if v > 0}
    days = sorted(daily)
    if len(days) < MIN_DAYS:
        return {}
    gaps = np.diff([d.toordinal() for d in days])
    if np.median(gaps) > 1.5:                        # weekly or monthly totals, not daily sales
        return {}

    g_test = growth_per_year if growth_for_test is None else growth_for_test
    key = hashlib.md5(repr((sorted(daily.items()), len(reviews), round(growth_per_year, 2), round(g_test, 2))).encode()).hexdigest()
    if key in _cache:
        return _cache[key]

    by_reviews = _complaints_by_day(reviews)

    # ---- 1. backtest: hide the last 8 weeks, train on the rest, compare with the simple method ----
    cut = days[-1] - timedelta(weeks=TEST_WEEKS)
    train = {d: v for d, v in daily.items() if d <= cut}
    test_d = [d for d in days if d > cut]
    accuracy = None
    if len(train) >= MIN_DAYS - 28 and len(test_d) >= 28:
        ml = fit_predict(train, by_reviews, g_test, test_d, quantiles=(0.5,))["pred"][0.5]
        simple = simple_daily(train, g_test, test_d)
        accuracy = weekly_errors(test_d, [daily[d] for d in test_d], {"ml": ml, "simple": simple})
        accuracy = {"weeks_tested": accuracy["weeks"], "ml_error": accuracy["ml"], "simple_error": accuracy["simple"]}

    # ---- 2. train on everything and forecast the next 2 years day by day ----
    start = days[-1] + timedelta(days=1)
    future = [start + timedelta(days=k) for k in range(728)]
    res = fit_predict(daily, by_reviews, growth_per_year, future)
    models = res["models"]
    preds = {q: res["log_pred"][q].tolist() for q in res["log_pred"]}

    p50 = np.expm1(np.array(preds[0.5]))
    y1, y2 = p50[:364].sum(), p50[364:728].sum()
    # range: daily quantiles mostly cancel out over a year, so the yearly range comes from growth uncertainty
    # (sales.py) plus the model's own spread, added by the caller
    spread = float(np.mean(np.array(preds[0.9]) - np.array(preds[0.1]))) / 2.56     # ~1 standard deviation (log)
    weekly = defaultdict(float)
    for d, v in zip(future, p50):
        weekly[d - timedelta(days=d.weekday())] += v
    weeks_out = [{"week": w.isoformat(), "amount": round(float(v), 2)} for w, v in sorted(weekly.items())
                 if w >= start][:26]                                   # full future weeks only

    imp = models[0.5].feature_importance(importance_type="gain")
    drivers, seen = [], set()
    for k in np.argsort(imp)[::-1]:
        label = uae_calendar.LABELS.get(FEATURES[k], FEATURES[k])
        if imp[k] > 0 and label not in seen and FEATURES[k] not in ("month", "dom"):
            seen.add(label); drivers.append(label)
        if len(drivers) == 4:
            break

    out = {"y1": float(y1), "y2": float(y2), "daily_spread": spread, "weekly": weeks_out, "accuracy": accuracy,
           "drivers": drivers, "days_used": len(days)}
    if len(_cache) > 50:
        _cache.clear()
    _cache[key] = out
    return out


def simple_daily(train: dict, growth_per_year: float, future: list) -> np.ndarray:
    """The simple method: the same day last year grown by the yearly growth; else the average of recent same weekdays."""
    out = []
    for d in future:
        last = train.get(d - timedelta(days=364))
        if last:
            out.append(last * (1 + growth_per_year / 100))
            continue
        recent = [train[x] for x in (d - timedelta(days=7 * k) for k in range(1, 60)) if x in train][:4]
        out.append(float(np.mean(recent)) if recent else 0.0)
    return np.array(out)


def weekly_errors(days: list, actual: list, methods: dict) -> dict:
    """Average weekly % error (MAPE) of each method over full weeks."""
    weeks, n = defaultdict(lambda: defaultdict(float)), defaultdict(int)
    for i, d in enumerate(days):
        w = d - timedelta(days=d.weekday())
        n[w] += 1
        weeks[w]["actual"] += actual[i]
        for name, pred in methods.items():
            weeks[w][name] += float(pred[i])
    typical = int(np.median(list(n.values())))
    full = [w for w in weeks if n[w] >= typical and weeks[w]["actual"] > 0]
    out = {"weeks": len(full)}
    for name in methods:
        out[name] = round(float(np.mean([abs(weeks[w][name] - weeks[w]["actual"]) / weeks[w]["actual"] for w in full])) * 100, 1) if full else None
    return out
