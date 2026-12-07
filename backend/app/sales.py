"""Sales next to reviews: reading sales files, weekly trends, plain-word insights, branch priorities and forecasts.

Everything here is plain arithmetic and statistics (numpy only), so the numbers are exact and repeatable.
Insights say sales and complaints "moved together"; they never claim one caused the other.
"""
import csv
import io
import math
import re
from collections import defaultdict
from datetime import date, timedelta
from typing import Optional

import numpy as np

# ---------- reading a sales file ----------

ALIASES = {
    "day": ("date", "day", "business_date", "order_date", "sales_date", "transaction_date", "created_at", "datetime"),
    "branch": ("branch", "location", "store", "outlet", "site", "branch_name", "restaurant"),
    "channel": ("channel", "order_type", "type", "source", "sales_channel", "service_type"),
    "amount": ("sales", "revenue", "net_sales", "total", "amount", "total_sales", "gross_sales", "sales_aed",
               "net_total", "total_price", "value"),
    "orders": ("orders", "transactions", "order_count", "count", "tickets", "covers", "checks", "receipts"),
    "product": ("product", "item", "item_name", "product_name", "menu_item", "dish", "sku_name", "service", "service_name"),
    "quantity": ("quantity", "qty", "units", "items_sold", "quantity_sold", "units_sold"),
}


def _norm(h: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", h.strip().lower()).strip("_")


def _money(v: str) -> Optional[float]:
    v = re.sub(r"[^0-9.\-]", "", str(v).replace(",", ""))
    try:
        return float(v) if v not in ("", "-", ".") else None
    except ValueError:
        return None


def parse_sales_csv(raw: str, parse_day) -> dict:
    """Reads daily sales, or a raw list of orders, into one row per day + branch + channel.

    Returns {"rows": [...], "skipped": n, "columns": {...}}. Raises ValueError with a readable message.
    """
    rows = [r for r in csv.reader(io.StringIO(raw)) if any(c.strip() for c in r)]
    if len(rows) < 2:
        raise ValueError("That file has no sales rows. It needs a header row and at least one day of sales.")
    header = [_norm(h) for h in rows[0]]
    col = {}
    for field, names in ALIASES.items():
        col[field] = next((i for i, h in enumerate(header) if h in names), None)
    if col["day"] is None or col["amount"] is None:
        raise ValueError(f"Couldn't find a date column and a sales column. Your columns: {', '.join(rows[0])}. "
                         "Name them 'date' and 'sales' (branch, orders and channel are optional).")

    totals = defaultdict(lambda: [0.0, 0, 0])          # (day, branch, channel) -> [amount, orders from column, rows]
    products = []                                     # when the file has an item column: sales by product too
    skipped = 0
    for r in rows[1:]:
        get = lambda f: r[col[f]].strip() if col[f] is not None and col[f] < len(r) else ""
        day, amount = parse_day(get("day")), _money(get("amount"))
        if day is None or amount is None:
            skipped += 1
            continue
        t = totals[(day, get("branch"), _channel(get("channel")))]
        t[0] += amount
        t[2] += 1
        if col["orders"] is not None:
            t[1] += int(_money(get("orders")) or 0)
        if col["product"] is not None and get("product"):
            q = _money(get("quantity")) if col["quantity"] is not None else None
            products.append({"day": day, "branch": get("branch"), "product": get("product"), "amount": amount, "quantity": q})
    if not totals:
        raise ValueError("No rows had both a readable date and a sales amount.")
    order_list = col["orders"] is None and (len(rows) - 1 - skipped) > len(totals)   # one row per order: count them
    out = [{"day": k[0], "branch": k[1], "channel": k[2], "amount": round(v[0], 2),
            "orders": v[1] if col["orders"] is not None else (v[2] if order_list else None)} for k, v in totals.items()]
    if products and col["orders"] is None:
        out = [{**o, "orders": None} for o in out]     # item rows aren't orders: don't count them as orders
    return {"rows": out, "products": products, "skipped": skipped,
            "columns": {f: (rows[0][i] if i is not None else None) for f, i in col.items()}}


def _channel(v: str) -> str:
    """Names the sales channel. Foodics numbers its order types: 1 dine-in, 2 pick-up, 3 delivery, 4 drive-thru."""
    v = v.strip().lower()
    numbered = {"1": "dine-in", "2": "takeaway", "3": "delivery", "4": "drive-thru"}
    if v in numbered:
        return numbered[v]
    if not v:
        return ""
    if any(w in v for w in ("deliver", "talabat", "deliveroo", "careem", "noon", "keeta", "aggregator")):
        return "delivery"
    if any(w in v for w in ("dine", "eat in", "eat-in", "table")):
        return "dine-in"
    if any(w in v for w in ("take", "pick", "collect")):
        return "takeaway"
    if "drive" in v:
        return "drive-thru"
    return v[:40]


# ---------- helpers ----------

def week_of(d: date) -> date:
    return d - timedelta(days=d.weekday())            # Monday


def _pct(a, b):
    return None if not b else (a - b) / b * 100


def _fmt_pct(p):
    return f"{abs(round(p))}%"


WEEKEND = (5, 6)                                       # Saturday, Sunday (UAE weekend)


# ---------- the dashboard ----------

def dashboard(sales: list, reviews: list, today: Optional[date] = None) -> dict:
    """sales: [{day, branch, channel, amount, orders}], reviews: [{day, branch, sentiment, topic}] (my business only)."""
    today = today or date.today()
    if not sales:
        return {"has_sales": False}

    days = sorted({s["day"] for s in sales})
    first, last = days[0], days[-1]
    branches = sorted({s["branch"] for s in sales if s["branch"]})
    channels = sorted({s["channel"] for s in sales if s["channel"]})

    # weekly sales (complete weeks only for trends and the forecast)
    wk = defaultdict(lambda: {"amount": 0.0, "orders": 0, "days": set(), "by_channel": defaultdict(float),
                              "orders_by_channel": defaultdict(int)})
    for s in sales:
        w = wk[week_of(s["day"])]
        w["amount"] += s["amount"]; w["days"].add(s["day"])
        w["orders"] += s["orders"] or 0
        if s["channel"]:
            w["by_channel"][s["channel"]] += s["amount"]
            w["orders_by_channel"][s["channel"]] += s["orders"] or 0
    weeks = sorted(wk)
    # a week only counts for trends when it's complete: the first and last week of a file are often cut short
    typical = int(np.median([len(wk[w]["days"]) for w in weeks]))     # 7 for most; 6 if closed one day a week
    complete = [w for i, w in enumerate(weeks) if not ((i == 0 or i == len(weeks) - 1) and len(wk[w]["days"]) < typical)]

    # weekly reviews
    rv = defaultdict(lambda: {"n": 0, "neg": 0, "topics": defaultdict(int)})
    for r in reviews:
        if r["day"] < first - timedelta(days=7) or r["day"] > last:
            continue
        x = rv[week_of(r["day"])]
        x["n"] += 1
        if r["sentiment"] == "negative":
            x["neg"] += 1; x["topics"][r["topic"]] += 1

    series = [{"week": w.isoformat(), "amount": round(wk[w]["amount"], 2), "orders": wk[w]["orders"],
               "reviews": rv[w]["n"], "negative": rv[w]["neg"],
               "negative_share": round(rv[w]["neg"] / rv[w]["n"] * 100, 1) if rv[w]["n"] else None,
               "partial": w not in complete} for w in weeks]

    # headline numbers
    last365 = [s["amount"] for s in sales if s["day"] > last - timedelta(days=365)]
    recent = sum(wk[w]["amount"] for w in complete[-4:])
    before = sum(wk[w]["amount"] for w in complete[-8:-4])
    kpis = {
        "first_day": first.isoformat(), "last_day": last.isoformat(), "weeks": len(complete),
        "total": round(sum(s["amount"] for s in sales), 2),
        "last_12_months": round(sum(last365), 2), "full_year": (last - first).days >= 360,
        "avg_week": round(float(np.mean([wk[w]["amount"] for w in complete])), 2) if complete else 0,
        "last_4_weeks": round(recent, 2), "change_4_weeks": _round(_pct(recent, before)) if len(complete) >= 8 else None,
        "reviews_with_dates": sum(x["n"] for x in rv.values()),
    }

    forecast = _forecast([wk[w]["amount"] for w in complete], complete)
    forecast = _with_ml(forecast, sales, reviews, complete)
    insights = _insights(complete, wk, rv, sales, reviews, channels, kpis)
    branch_rows = _branches(sales, reviews, branches, last)
    return {"has_sales": True, "branches": branches, "channels": channels, "kpis": kpis, "series": series,
            "forecast": forecast, "pace": pace([wk[w]["amount"] for w in complete], complete),
            "insights": insights, "branch_table": branch_rows}


def _round(x, n=1):
    return None if x is None else round(x, n)


# ---------- forecast ----------

def _forecast(y: list, weeks: list) -> dict:
    """Next 12 months and the 12 months after that, with a likely range (10th to 90th percentile).

    - More than a year of data: year-on-year method. Growth = this year's weeks vs the same weeks last year
      (seasons cancel out), applied to the last 52 weeks. The range comes from how much that growth varies.
    - 8 weeks to a year: a simple trend on the weekly totals, damped so a short burst isn't stretched for two years.
      Seasons can't be measured yet, so confidence is marked low or medium.
    """
    n = len(y)
    if n < 8:
        return {"available": False, "reason": f"Forecasts need at least 8 full weeks of sales. You have {n}."}
    y = np.array(y, dtype=float)
    rng = np.random.default_rng(42)

    if n >= 60:
        k = min(26, n - 52)                                   # recent weeks that have a "same week last year"
        ratios = np.array([y[-i] / y[-i - 52] for i in range(1, k + 1) if y[-i - 52] > 0])
        g = float(np.exp(np.mean(np.log(ratios))) - 1)
        boot = np.array([np.exp(np.mean(np.log(rng.choice(ratios, len(ratios))))) - 1 for _ in range(2000)])
        noise = float(np.std(np.log(ratios)))                 # week-to-week wobble
        base = float(y[-52:].sum())
        y1 = base * (1 + boot) * np.exp(rng.normal(0, noise / math.sqrt(52), 2000))
        g2 = boot * 0.8                                       # growth usually slows; assume 80% of it in year 2
        y2 = y1 * (1 + g2) * np.exp(rng.normal(0, noise * 1.5 / math.sqrt(52), 2000))
        last52 = y[-52:]
        weekly = [{"week": (weeks[-1] + timedelta(weeks=i + 1)).isoformat(), "amount": round(float(last52[i] * (1 + g)), 2)}
                  for i in range(26)]
        return {"available": True, "method": "year_on_year", "confidence": "good" if n >= 78 else "medium",
                "weeks_used": n, "growth_per_year": round(g * 100, 1),
                "next_12_months": {"expected": round(base * (1 + g), 2), "low": round(float(np.percentile(y1, 10)), 2),
                                   "high": round(float(np.percentile(y1, 90)), 2)},
                "year_2": {"expected": round(base * (1 + g) * (1 + 0.8 * g), 2), "low": round(float(np.percentile(y2, 10)), 2),
                           "high": round(float(np.percentile(y2, 90)), 2)},
                "weekly": weekly}

    y = np.clip(y, max(1.0, float(y[y > 0].min()) if (y > 0).any() else 1.0), None)
    t = np.arange(n, dtype=float)
    X = np.column_stack([np.ones(n), t])
    ly = np.log(y)
    beta, *_ = np.linalg.lstsq(X, ly, rcond=None)
    resid = ly - X @ beta
    s2 = float(resid @ resid / max(n - 2, 1))
    cov = s2 * np.linalg.pinv(X.T @ X)
    # less than a year can't tell growth from seasons (Dubai's winter rush looks like growth),
    # so keep the yearly trend within +/-20% and widen the range to match
    limit = math.log(1.20) / 52
    capped = abs(beta[1]) > limit
    if capped:
        beta[1] = math.copysign(limit, beta[1])
        cov[1, 1] = max(cov[1, 1], (limit / 1.28) ** 2)
    # Start the forecast from where sales are now (the last 4 weeks), not from where the trend line through all the
    # history says they should be: after a seasonal dip or a jump, the line can sit 10-20% away from today's level.
    # Found in a holdout test (upload history, hide the next 13 weeks, compare).
    k = min(4, n)
    recent = float(np.mean(ly[-k:])) - beta[1] * (n - 1 - (k - 1) / 2)
    beta[0] = ANCHOR * recent + (1 - ANCHOR) * beta[0]
    h = np.arange(1, 105, dtype=float)
    damped = (n - 1) + np.cumsum(0.98 ** h)
    Xf = np.column_stack([np.ones_like(h), damped])
    draws = rng.multivariate_normal(beta, cov, size=2000)
    paths = np.exp(draws @ Xf.T + rng.normal(0, math.sqrt(s2), size=(2000, len(h))))
    central = np.exp(Xf @ beta + s2 / 2)
    y1, y2 = paths[:, :52].sum(1), paths[:, 52:].sum(1)
    return {"available": True, "method": "trend", "confidence": "medium" if n >= 26 else "low", "weeks_used": n,
            "growth_per_year": round((math.exp(beta[1] * 52) - 1) * 100, 1),
            "note": ("Seasons (like quiet summers) aren't included until there's more than a year of sales."
                     + (" Recent growth was very fast, so the forecast assumes it settles to at most 20% a year." if capped else "")),
            "next_12_months": {"expected": round(float(central[:52].sum()), 2), "low": round(float(np.percentile(y1, 10)), 2),
                               "high": round(float(np.percentile(y1, 90)), 2)},
            "year_2": {"expected": round(float(central[52:].sum()), 2), "low": round(float(np.percentile(y2, 10)), 2),
                       "high": round(float(np.percentile(y2, 90)), 2)},
            "weekly": [{"week": (weeks[-1] + timedelta(weeks=int(k))).isoformat(), "amount": round(float(v), 2)}
                       for k, v in zip(h[:26], central[:26])]}


def _with_ml(fc: dict, sales: list, reviews: list, complete: list) -> dict:
    """Use the machine-learning forecast when it beat the simple method on the business's own last 8 weeks."""
    if not fc.get("available"):
        return fc
    try:
        from . import forecast_ml
        # without a year-on-year comparison, the trend can't fully tell growth from seasons (Dubai's summer dip looks
        # like decline), so the ML part uses half of it, capped at +/-10% a year, and its calendar features do the rest
        def ml_growth(f):
            return f["growth_per_year"] if f.get("method") == "year_on_year" else max(-10.0, min(10.0, f["growth_per_year"] / 2))
        g = ml_growth(fc)
        # the 8-week test must not see those 8 weeks, not even through the growth rate: work it out again without them
        weekly = defaultdict(float)
        for r in sales:
            weekly[r["day"] - timedelta(days=r["day"].weekday())] += r["amount"]
        before = [w for w in complete if w <= complete[-1] - timedelta(weeks=forecast_ml.TEST_WEEKS)]
        fc_before = _forecast([weekly[w] for w in before], before) if len(before) >= 8 else {}
        g_test = ml_growth(fc_before) if fc_before.get("available") else g
        ml = forecast_ml.forecast(sales, reviews, g, complete[-1], growth_for_test=g_test)
    except Exception as e:                     # never let the ML step break the dashboard
        print("ML forecast skipped:", e)
        return fc
    if not ml:
        return {**fc, "ml": {"used": False, "reason": "needs about 4 months of daily sales"}}
    acc = ml.get("accuracy")
    info = {"accuracy": acc, "drivers": ml["drivers"], "days_used": ml["days_used"]}
    # under a year the ML has seen each season once at most: ask it to win clearly (by 10%), not by luck on 8 weeks
    margin = 1.0 if fc.get("method") == "year_on_year" else 0.9
    if not acc or acc["ml_error"] >= acc["simple_error"] * margin:
        return {**fc, "ml": {"used": False, **info, "reason": "the simple method was as accurate on your recent weeks"}}

    def scaled(stat, value):
        lo = stat["low"] / stat["expected"] if stat["expected"] else 0.9
        hi = stat["high"] / stat["expected"] if stat["expected"] else 1.1
        widen = math.exp(1.28 * ml["daily_spread"] / math.sqrt(52))          # the model's own week-to-week wobble
        return {"expected": round(value, 2), "low": round(value * lo / widen, 2), "high": round(value * hi * widen, 2)}

    if fc.get("method") != "year_on_year":
        # under ~14 months, yearly totals depend mostly on growth, which needs a year-on-year comparison:
        # keep the statistical totals, and use the ML for the week-by-week shape (holidays, Ramadan, paydays)
        ratio = fc["next_12_months"]["expected"] / ml["y1"] if ml["y1"] else 1.0
        weekly = [{"week": w["week"], "amount": round(w["amount"] * ratio, 2)} for w in ml["weekly"]] or fc["weekly"]
        return {**fc, "weekly": weekly, "ml": {"used": True, "shape_only": True, **info}}
    return {**fc, "method": "ml", "next_12_months": scaled(fc["next_12_months"], ml["y1"]),
            "year_2": scaled(fc["year_2"], ml["y2"]), "weekly": ml["weekly"] or fc["weekly"],
            "ml": {"used": True, **info}}


# ---------- insights in plain words ----------

DAMP = 0.3
ANCHOR = 0.5          # halfway between the trend line and the last 4 weeks: best in the four-season holdout test


def pace(y: list, weeks: list) -> dict:
    """If sales keep growing (or shrinking) at the pace of recent weeks, where do they get to?

    Works from 3 full weeks, so even a small shop that typed in a few weeks gets an answer.
    With a year and more, the pace is this year vs the same weeks last year, applied to last year's months (keeps seasons).
    Otherwise it's a robust (Theil-Sen) trend through the last weeks, on a log scale so growth compounds.
    """
    n = len(y)
    if n < 3:
        return {"available": False, "reason": f"Needs at least 3 full weeks of sales. You have {n}."}
    y = np.asarray(y, float)
    months = []
    start = weeks[-1] + timedelta(days=7)
    if n >= 56:                                   # up to 13 recent weeks against the same weeks a year earlier (keeps seasons)
        k = min(13, n - 52)
        recent, year_ago = y[-k:].sum(), y[-52 - k:-52].sum()
        g = recent / year_ago - 1 if year_ago > 0 else 0.0
        g = float(np.clip(g, -0.5, 1.0))
        by_week = dict(zip(weeks, y))
        for m in range(12):
            wk = [start + timedelta(days=7 * k) for k in range(52) if (start + timedelta(days=7 * k)).month == (start.month + m - 1) % 12 + 1]
            wk = [w for w in wk if (w - start).days < 366]
            base = sum(by_week.get(w - timedelta(days=364), y[-52:].mean()) for w in wk)
            months.append(float(base * (1 + g)))
        per_month = (1 + g) ** (1 / 12) - 1
        lo_g, hi_g = g - 0.05, g + 0.05
        basis = f"your last {k} weeks against the same weeks last year ({_round(g * 100):+}%)"
        scale = lambda lo_hi: (1 + lo_hi) / (1 + g) if 1 + g > 0 else 1
        low, high = [v * scale(lo_g) for v in months], [v * scale(hi_g) for v in months]
    else:
        use = y[-min(n, 26):]
        ly = np.log(np.maximum(use, 1.0))
        t = np.arange(len(use))
        slopes = np.array([(ly[j] - ly[i]) / (j - i) for i in range(len(use)) for j in range(i + 1, len(use))])
        # Damped to 30% of the raw trend and anchored on the last 4 weeks: in backtests on real and simulated sales,
        # an undamped trend overshot badly (seasons look like growth over a few months). See GulfMix_Sales_ML.ipynb.
        b = float(np.median(slopes)) * DAMP
        cap = np.log(1.05 if n < 8 else 1.10 if n < 26 else 1.15) / 4.35   # short runs are noisy: cap the monthly pace
        b = float(np.clip(b, -cap, cap))
        lo_b, hi_b = (float(np.clip(q * DAMP, -cap, cap)) for q in np.percentile(slopes, [20, 80]))
        level = float(np.mean((ly - b * t)[-4:])) + b * (len(use) - 1)   # where sales are now
        def path(slope):
            out = []
            for m in range(12):
                k0, k1 = m * 4.35, (m + 1) * 4.35
                ks = np.arange(np.ceil(k0), np.ceil(k1)) + 1
                out.append(float(np.exp(level + slope * ks).sum() * (4.35 / max(len(ks), 1))))
            return out
        months, low, high = path(b), path(lo_b), path(hi_b)
        per_month = float(np.exp(b * 4.35) - 1)
        basis = f"the trend of your last {len(use)} weeks"
    labels = [(start + timedelta(days=round(30.44 * m))).isoformat() for m in range(12)]   # each "month" starts here
    tot = lambda arr, k: round(float(sum(arr[:k])), 2)
    return {"available": True, "weeks_used": n, "growth_per_month": _round(per_month * 100), "basis": basis,
            "confidence": "good" if n >= 56 else "medium" if n >= 12 else "low",
            "next_month": tot(months, 1), "next_3_months": tot(months, 3), "next_6_months": tot(months, 6),
            "next_12_months": {"expected": tot(months, 12), "low": tot(low, 12), "high": tot(high, 12)},
            "monthly": [{"month": l, "amount": round(v, 2)} for l, v in zip(labels, months)]}


def _local_change(values: dict, keys: list, picked: set, span: int = 3):
    """Average % difference of the picked weeks against nearby weeks (within `span` weeks) that weren't picked.

    Comparing with neighbouring weeks removes seasons (busy winter, quiet summer) from the comparison.
    """
    diffs = []
    for i, k in enumerate(keys):
        if k not in picked:
            continue
        near = [values[keys[j]] for j in range(max(0, i - span), min(len(keys), i + span + 1))
                if keys[j] not in picked and values[keys[j]] > 0]
        if len(near) >= 2 and values[k] > 0:
            diffs.append(values[k] / float(np.mean(near)) - 1)
    return (float(np.mean(diffs)) * 100, len(diffs)) if diffs else (None, 0)


def _special_week(w) -> bool:
    """Ramadan, Eid and National Day weeks behave differently, so they're left out of complaint comparisons."""
    from . import uae_calendar
    for k in range(7):
        f = uae_calendar.features(w + timedelta(days=k))
        if f["ramadan"] or f["eid"] or f["national_day"]:
            return True
    return False


def _insights(complete, wk, rv, sales, reviews, channels, kpis) -> list:
    out = []
    normal = [w for w in complete if not _special_week(w)]
    ch = kpis.get("change_4_weeks")
    if ch is not None and abs(ch) >= 1:
        out.append({"kind": "trend", "text": f"Sales in the last 4 weeks were {_fmt_pct(ch)} {'higher' if ch > 0 else 'lower'} than the 4 weeks before."})

    if kpis["reviews_with_dates"] == 0:
        out.append({"kind": "setup", "text": "Add your own Google reviews to see how complaints and sales move together."})
        return out

    branches = sorted({s["branch"] for s in sales if s["branch"]})
    scopes = [("", sales, reviews)]
    for b in branches:
        rb = [r for r in reviews if r["branch"].strip().lower() == b.lower()]
        if rb:
            scopes.append((b, [s for s in sales if s["branch"] == b], rb))

    found = []
    for branch, s_scope, r_scope in scopes:
        where = f" at {branch}" if branch else ""
        weekly = defaultdict(lambda: {"amount": 0.0, "ch_amount": defaultdict(float), "ch_orders": defaultdict(int)})
        for x in s_scope:
            wv = weekly[week_of(x["day"])]
            wv["amount"] += x["amount"]
            if x["channel"]:
                wv["ch_amount"][x["channel"]] += x["amount"]; wv["ch_orders"][x["channel"]] += x["orders"] or 0
        keys = [w for w in normal if w in weekly]
        neg = defaultdict(lambda: defaultdict(int))
        for r in r_scope:
            if r["sentiment"] == "negative":
                neg[week_of(r["day"])][r["topic"]] += 1

        for topic in sorted({t for w in keys for t in neg[w]}):
            counts = np.array([neg[w].get(topic, 0) for w in keys], dtype=float)
            if counts.sum() < 4:
                continue
            thresh = max(2.0, float(counts.mean() + 1.5 * counts.std()))
            picked = {w for w, c in zip(keys, counts) if c >= thresh}
            if not (2 <= len(picked) <= len(keys) // 3):
                continue
            if topic == "delivery" and "delivery" in channels:
                has_orders = any(weekly[w]["ch_orders"].get("delivery") for w in keys)
                field = "ch_orders" if has_orders else "ch_amount"
                values = {w: weekly[w][field].get("delivery", 0) for w in keys}
                what = "delivery orders" if has_orders else "delivery sales"
            else:
                values, what = {w: weekly[w]["amount"] for w in keys}, "sales"
            diff, n = _local_change(values, keys, picked)
            # strong enough to mention: 3+ weeks and 8%+, or 2 weeks and 15%+
            if diff is None or n < 2 or (n == 2 and abs(diff) < 15) or abs(diff) < 8 or (diff > 0 and diff < 12):
                continue
            weeks_txt = f"{n} weeks" if n > 1 else "week"
            if diff < 0:
                text = f"In the {weeks_txt} when {topic} complaints rose{where}, {what} were {_fmt_pct(diff)} lower than in the weeks around them."
            else:
                text = f"{topic.capitalize()} complaints rose{where} in {n} of the busiest weeks ({what} {_fmt_pct(diff)} higher). Extra staff or prep at peak times may help."
            found.append((abs(diff) + (1 if branch else 0), {"kind": "topic", "topic": topic, "branch": branch, "text": text}))

        # weekends with a complaint vs nearby weekends without one
        daily = defaultdict(float)
        for x in s_scope:
            daily[x["day"]] += x["amount"]
        weekend_days = sorted(d for d in daily if d.weekday() in WEEKEND and not _special_week(week_of(d)))
        by_topic = defaultdict(set)
        for r in r_scope:
            if r["sentiment"] == "negative" and r["day"].weekday() in WEEKEND:
                by_topic[r["topic"]].add(r["day"])
        for topic, dset in by_topic.items():
            ratios = []
            for d in dset:
                if d not in daily or _special_week(week_of(d)):
                    continue
                near = [daily[x] for x in weekend_days if x not in dset and abs((x - d).days) <= 28]
                if len(near) >= 3:
                    ratios.append(daily[d] / float(np.mean(near)) - 1)
            if len(ratios) < 4:
                continue
            diff = float(np.mean(ratios)) * 100
            if diff <= -8:
                found.append((abs(diff) + (1 if branch else 0), {"kind": "weekend", "topic": topic, "branch": branch,
                              "text": f"Weekends with '{topic}' complaints had {_fmt_pct(diff)} lower sales{where} than nearby weekends."}))

    # keep the strongest, one message per topic per place, and never two that point different ways
    seen = set()
    for _, ins in sorted(found, key=lambda z: -z[0]):
        k = (ins["topic"], ins["branch"])
        if k in seen or (ins["branch"] and (ins["topic"], "") in seen) or \
                (not ins["branch"] and any(t == ins["topic"] for t, _ in seen)):
            continue
        seen.add(k)
        out.append(ins)
        if len(out) >= 5:
            break
    return out


# ---------- branches: where to act first ----------

def _branches(sales, reviews, branches, last) -> list:
    if not branches:
        return []
    rows = []
    cut4, cut8 = last - timedelta(days=28), last - timedelta(days=56)
    rcut = last - timedelta(days=56)
    for b in branches:
        bs = [s for s in sales if s["branch"] == b]
        now = sum(s["amount"] for s in bs if s["day"] > cut4)
        prev = sum(s["amount"] for s in bs if cut8 < s["day"] <= cut4)
        br = [r for r in reviews if r["branch"].strip().lower() == b.strip().lower()]
        rec, old = [r for r in br if r["day"] > rcut], [r for r in br if r["day"] <= rcut]
        share = lambda rs: (sum(r["sentiment"] == "negative" for r in rs) / len(rs) * 100) if len(rs) >= 3 else None
        s_now, s_old = share(rec), share(old)
        neg_topics = defaultdict(int)
        for r in rec:
            if r["sentiment"] == "negative":
                neg_topics[r["topic"]] += 1
        ly_lo, ly_hi = cut4 - timedelta(days=364), last - timedelta(days=364)
        has_last_year = any(x["day"] <= ly_lo for x in bs)
        if has_last_year:          # same 4 weeks last year: seasons cancel out
            prev = sum(x["amount"] for x in bs if ly_lo < x["day"] <= ly_hi)
            comp_prev = sum(x["amount"] for x in sales if ly_lo < x["day"] <= ly_hi)
        else:
            comp_prev = sum(x["amount"] for x in sales if cut8 < x["day"] <= cut4)
        sales_change = _pct(now, prev)
        company = _pct(sum(x["amount"] for x in sales if x["day"] > cut4), comp_prev)
        vs_others = (sales_change - company) if (sales_change is not None and company is not None and len(branches) > 1) else None
        neg_change = (s_now - s_old) if (s_now is not None and s_old is not None) else None
        down = (vs_others if vs_others is not None else sales_change)
        down = down is not None and down <= -3
        worse = neg_change is not None and neg_change >= 3
        status = "act" if down and worse else "watch" if (down or worse) else "ok"
        rows.append({"branch": b, "last_4_weeks": round(now, 2), "sales_change": _round(sales_change), "vs_other_branches": _round(vs_others),
                     "compared_with": "same weeks last year" if has_last_year else "the 4 weeks before",
                     "negative_share": _round(s_now), "negative_change": _round(neg_change),
                     "reviews": len(br), "top_complaint": max(neg_topics, key=neg_topics.get) if neg_topics else None,
                     "status": status})
    order = {"act": 0, "watch": 1, "ok": 2}
    return sorted(rows, key=lambda r: (order[r["status"]], r["sales_change"] if r["sales_change"] is not None else 0))


# ---------- weekly report (sales only) ----------

def weekly_report(sales: list, week: Optional[date] = None) -> dict:
    """One week of sales compared with the week before and the same week last year, by branch, channel and day."""
    if not sales:
        return {"has_sales": False}
    by_week_days = defaultdict(set)
    for s in sales:
        by_week_days[week_of(s["day"])].add(s["day"])
    weeks_all = sorted(by_week_days)
    typical = int(np.median([len(v) for v in by_week_days.values()]))
    full = [w for w in weeks_all if len(by_week_days[w]) >= typical]
    if not full:
        full = weeks_all
    week = week_of(week) if week else full[-1]
    if week not in by_week_days:
        week = full[-1]

    def total(start, filt=lambda s: True):
        end = start + timedelta(days=7)
        return sum(s["amount"] for s in sales if start <= s["day"] < end and filt(s))

    def orders(start, filt=lambda s: True):
        end = start + timedelta(days=7)
        xs = [s["orders"] for s in sales if start <= s["day"] < end and filt(s) and s["orders"] is not None]
        return sum(xs) if xs else None

    prev, ly = week - timedelta(days=7), week - timedelta(days=364)
    has_ly = any(s["day"] < ly + timedelta(days=7) for s in sales) and total(ly) > 0
    t, tp, tl = total(week), total(prev), (total(ly) if has_ly else None)
    o, op = orders(week), orders(prev)

    def compare(filt):
        a, b = total(week, filt), total(prev, filt)
        c = total(ly, filt) if has_ly else None
        return {"amount": round(a, 2), "vs_last_week": _round(_pct(a, b)), "vs_last_year": _round(_pct(a, c)) if c else None}

    branches = sorted({s["branch"] for s in sales if s["branch"]})
    channels = sorted({s["channel"] for s in sales if s["channel"]})
    daily = defaultdict(float)
    for s in sales:
        if week <= s["day"] < week + timedelta(days=7):
            daily[s["day"]] += s["amount"]
    days = [{"day": d.isoformat(), "weekday": d.strftime("%A"), "amount": round(v, 2)} for d, v in sorted(daily.items())]
    best = max(days, key=lambda d: d["amount"]) if days else None
    worst = min(days, key=lambda d: d["amount"]) if days else None

    ytd_start = date(week.year, 1, 1)
    ytd_end = week + timedelta(days=7)
    ytd = sum(s["amount"] for s in sales if ytd_start <= s["day"] < ytd_end)
    ytd_ly_start, ytd_ly_end = date(week.year - 1, 1, 1), ytd_end - timedelta(days=364)
    has_ytd_ly = any(s["day"] <= ytd_ly_start + timedelta(days=7) for s in sales)
    ytd_ly = sum(s["amount"] for s in sales if ytd_ly_start <= s["day"] < ytd_ly_end) if has_ytd_ly else None

    last4 = [w for w in full if w <= week][-8:]
    return {
        "has_sales": True, "week": week.isoformat(), "week_end": (week + timedelta(days=6)).isoformat(),
        "weeks": [w.isoformat() for w in full[-16:]][::-1],
        "total": round(t, 2), "vs_last_week": _round(_pct(t, tp)), "vs_last_year": _round(_pct(t, tl)) if tl else None,
        "last_week_total": round(tp, 2), "last_year_total": round(tl, 2) if tl else None,
        "orders": o, "orders_vs_last_week": _round(_pct(o, op)) if (o is not None and op) else None,
        "avg_ticket": round(t / o, 2) if o else None, "avg_ticket_last_week": round(tp / op, 2) if op else None,
        "by_branch": [{"name": b, **compare(lambda s, b=b: s["branch"] == b)} for b in branches],
        "by_channel": [{"name": c, **compare(lambda s, c=c: s["channel"] == c)} for c in channels],
        "days": days, "best_day": best, "worst_day": worst,
        "year_to_date": round(ytd, 2), "year_to_date_vs_last_year": _round(_pct(ytd, ytd_ly)) if ytd_ly else None,
        "recent_weeks": [{"week": w.isoformat(), "amount": round(total(w), 2)} for w in last4],
    }


# ---------- monthly targets ----------

def target_progress(sales: list, targets: dict, today: Optional[date] = None) -> list:
    """For this month's targets (whole company and per branch): sales so far, where the month is heading, and what's
    needed per remaining day. "Heading for" = sales so far + each remaining day at the average of the same weekday
    over the last 4 weeks (weekends and weekdays differ a lot in Dubai)."""
    if not sales or not targets:
        return []
    last = max(s["day"] for s in sales)
    today = today or last
    month = date(last.year, last.month, 1)
    key = month.strftime("%Y-%m")
    nxt = date(month.year + month.month // 12, month.month % 12 + 1, 1)
    out = []
    for name in [""] + sorted({s["branch"] for s in sales if s["branch"]}):
        t = targets.get(key if not name else f"{key}|{name}")
        if not t:
            continue
        rows = [s for s in sales if (not name or s["branch"] == name)]
        daily = defaultdict(float)
        for s in rows:
            daily[s["day"]] += s["amount"]
        mtd = sum(v for d, v in daily.items() if month <= d <= last)
        remaining = [month + timedelta(days=k) for k in range((nxt - month).days) if month + timedelta(days=k) > last]
        def typical(d):
            same = [daily[x] for x in (d - timedelta(days=7 * k) for k in range(1, 9)) if x in daily and x <= last][:4]
            if not same:
                same = [v for x, v in daily.items() if (last - x).days < 28]
            return float(np.mean(same)) if same else 0.0
        heading = mtd + sum(typical(d) for d in remaining)
        out.append({"branch": name, "month": key, "target": round(float(t), 2), "so_far": round(mtd, 2),
                    "heading_for": round(heading, 2), "on_track": heading >= t,
                    "gap": round(heading - t, 2), "days_left": len(remaining),
                    "needed_per_day": round(max(0.0, t - mtd) / len(remaining), 2) if remaining else None,
                    "share_done": round(mtd / t * 100, 1)})
    return out


# ---------- sales by product ----------

def products_report(rows: list, weeks: int = 4) -> dict:
    """Best sellers, what's rising and falling (last `weeks` weeks vs the weeks before), and the few products that make
    most of the money (Pareto / ABC)."""
    if not rows:
        return {"has_products": False}
    last = max(r["day"] for r in rows)
    cut, prev_cut = last - timedelta(days=7 * weeks), last - timedelta(days=14 * weeks)
    now, before, qty = defaultdict(float), defaultdict(float), defaultdict(float)
    for r in rows:
        if r["day"] > cut:
            now[r["product"]] += r["amount"]
            if r.get("quantity"):
                qty[r["product"]] += r["quantity"]
        elif r["day"] > prev_cut:
            before[r["product"]] += r["amount"]
    total = sum(now.values()) or 1.0
    ranked = sorted(now.items(), key=lambda kv: -kv[1])
    cum, items = 0.0, []
    for p, v in ranked:
        cum += v
        items.append({"product": p, "amount": round(v, 2), "share": round(v / total * 100, 1),
                      "quantity": round(qty[p], 1) if p in qty else None,
                      "change": _round(_pct(v, before.get(p))) if before.get(p) else None,
                      "group": "A" if cum / total <= 0.8 or not items else ("B" if cum / total <= 0.95 else "C")})
    moved = [i for i in items if i["change"] is not None and (now[i["product"]] + before[i["product"]]) / total > 0.01]
    a_count = sum(i["group"] == "A" for i in items)
    return {"has_products": True, "weeks": weeks, "period_end": last.isoformat(), "products": len(items),
            "top": items[:15], "rising": sorted([m for m in moved if m["change"] > 10], key=lambda m: -m["change"])[:5],
            "falling": sorted([m for m in moved if m["change"] < -10], key=lambda m: m["change"])[:5],
            "a_products": a_count,
            "pareto": f"{a_count} of {len(items)} products make 80% of sales" if items else "",
            "new": [p for p in now if p not in before and before][:5],
            "stopped": [p for p in before if p not in now][:5]}
