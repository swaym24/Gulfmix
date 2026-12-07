"""The emails GulfMix sends by itself: the Monday weekly report and an alert when a day's sales are unusual.

A free server sleeps when nobody visits, so nothing inside it can keep time. A free GitHub Actions schedule
(.github/workflows/gulfmix-daily.yml) calls POST /tasks/daily every morning, which wakes the server and runs run_daily().
"""
import html as _html
import os
from datetime import date, timedelta
from typing import Optional

from . import anomalies, db, mailer, sales

SITE = lambda: (os.getenv("FRONTEND_URL", "").rstrip("/") or "http://localhost:5173")
ALERT_WITHIN_DAYS = 3          # only alert about recent days: an unusual day from last month is news to nobody


def money(v, currency="AED") -> str:
    return f"{currency} {v:,.0f}"


def pct(v) -> str:
    return "no comparison" if v is None else f"{'+' if v > 0 else ''}{v:.1f}%"


def _wrap(title: str, body: str, button: str, link: str) -> str:
    return f"""<div style="font-family:Arial,sans-serif;max-width:560px;color:#1f2d2a;font-size:15px;line-height:1.5">
<p style="font-size:13px;color:#5b6b66;margin:0">GulfMix</p>
<h1 style="font-size:22px;margin:4px 0 16px">{_html.escape(title)}</h1>
{body}
<p style="margin:24px 0"><a href="{link}" style="background:#1f2d2a;color:#fff;padding:10px 18px;border-radius:999px;text-decoration:none">{button}</a></p>
<p style="font-size:12px;color:#5b6b66">You get this because you're in this company on GulfMix. The owner can turn these emails off in Account.</p>
</div>"""


def weekly_email(company: str, rep: dict, forecast_week: Optional[float], currency="AED"):
    """Subject, text and HTML for one week. Numbers come straight from the Weekly report page."""
    week = date.fromisoformat(rep["week"])
    title = f"{company}: week of {week.strftime('%-d %b')}"
    lines = [f"Sales {money(rep['total'], currency)}: {pct(rep['vs_last_week'])} on the week before"
             + (f", {pct(rep['vs_last_year'])} on the same week last year" if rep.get("vs_last_year") is not None else "") + "."]
    if rep.get("best_day") and rep.get("worst_day"):
        lines.append(f"Best day {rep['best_day']['weekday']} ({money(rep['best_day']['amount'], currency)}), "
                     f"quietest {rep['worst_day']['weekday']} ({money(rep['worst_day']['amount'], currency)}).")
    for b in rep.get("by_branch", []):
        lines.append(f"{b['name']}: {money(b['amount'], currency)}, {pct(b['vs_last_week'])} on the week before.")
    if forecast_week:
        lines.append(f"This week's estimate: {money(forecast_week, currency)}.")
    text = "\n".join(lines) + f"\n\nOpen the full report: {SITE()}"
    body = "".join(f"<p style='margin:0 0 8px'>{_html.escape(l)}</p>" for l in lines)
    return title, text, _wrap(title, body, "Open the weekly report", SITE())


def alert_email(company: str, day: dict, currency="AED"):
    d = date.fromisoformat(day["day"])
    word = "higher" if day["direction"] == "high" else "lower"
    title = f"{company}: {d.strftime('%A %-d %b')} sales were unusually {'high' if day['direction'] == 'high' else 'low'}"
    lines = [f"Sales were {money(day['actual_amount'], currency)}, about {abs(day['gap_pct']):.0f}% {word} than the "
             f"{money(day['expected_amount'], currency)} GulfMix expected for that day."]
    if day.get("reasons"):
        lines.append("Around then: " + ", ".join(day["reasons"]) + ".")
    lines.append("Worth a quick check: a big order, a closed branch, a delivery-app outage or a till problem usually explains it.")
    text = "\n".join(lines) + f"\n\n{SITE()}"
    body = "".join(f"<p style='margin:0 0 8px'>{_html.escape(l)}</p>" for l in lines)
    return title, text, _wrap(title, body, "See it in GulfMix", SITE())


def _send_all(emails, subject, text, html) -> int:
    sent = 0
    for e in emails:
        try:
            sent += bool(mailer.send(e, subject, text, html))
        except Exception as err:
            print("Email to", e, "failed:", err)
    return sent


def weekly_for(ws: dict, emails: list, force: bool = False, today: Optional[date] = None) -> dict:
    """Send last full week's report if it hasn't been sent yet (or always, when force)."""
    today = today or date.today()
    rows = db.sales_rows(ws["id"])
    if not rows:
        return {"sent": 0, "reason": "no sales yet"}
    this_monday = today - timedelta(days=today.weekday())
    rep = sales.weekly_report(rows, this_monday - timedelta(days=7))
    if not rep.get("has_sales"):
        return {"sent": 0, "reason": "no full week yet"}
    if not force and rep["week"] != (this_monday - timedelta(days=7)).isoformat():
        return {"sent": 0, "reason": "last week's sales aren't in yet"}
    if not force and ws.get("last_weekly_sent") == rep["week"]:
        return {"sent": 0, "reason": "already sent"}
    dash = sales.dashboard(rows, [])
    fw = dash["forecast"]["weekly"][0]["amount"] if dash.get("forecast", {}).get("available") and dash["forecast"].get("weekly") else None
    subject, text, html = weekly_email(ws.get("business") or "Your company", rep, fw, ws.get("currency") or "AED")
    sent = _send_all(emails, subject, text, html)
    if not force:
        db.update_company(ws["id"], last_weekly_sent=rep["week"])
    return {"sent": sent, "week": rep["week"]}


def alerts_for(ws: dict, emails: list, today: Optional[date] = None) -> dict:
    today = today or date.today()
    rows = db.sales_rows(ws["id"])
    if len({r["day"] for r in rows}) < anomalies.MIN_DAYS:
        return {"sent": 0, "reason": "not enough sales yet"}
    found = anomalies.find(rows, db.my_dated_reviews(ws["id"], ws.get("business", "")), recent_days=ALERT_WITHIN_DAYS + 1)
    if not found.get("available"):
        return {"sent": 0, "reason": found.get("reason")}
    new = [d for d in found["recent"] if not d["explained"] and d["day"] > (ws.get("last_alert_day") or "")
           and (today - date.fromisoformat(d["day"])).days <= ALERT_WITHIN_DAYS]
    if not new:
        return {"sent": 0, "reason": "nothing unusual"}
    day = max(new, key=lambda d: d["day"])
    subject, text, html = alert_email(ws.get("business") or "Your company", day, ws.get("currency") or "AED")
    sent = _send_all(emails, subject, text, html)
    db.update_company(ws["id"], last_alert_day=day["day"])
    return {"sent": sent, "day": day["day"]}


def run_daily(today: Optional[date] = None, refresh_reviews=None) -> dict:
    """Every morning: alerts for every company; on Mondays (or if the Monday run was missed) the weekly report;
    and once a week the newest Google reviews for branches linked to Google."""
    today = today or date.today()
    report = []
    for ws in db.all_companies():
        emails = ws["emails"]
        r = {"company": ws.get("business"), "people": len(emails)}
        try:
            if emails and ws.get("notify_alerts", 1):
                r["alert"] = alerts_for(ws, emails, today)
            if emails and ws.get("notify_weekly", 1):
                r["weekly"] = weekly_for(ws, emails, today=today)
            if refresh_reviews and (today - date.fromisoformat(ws.get("last_reviews_refresh") or "2000-01-01")).days >= 7:
                r["reviews"] = refresh_reviews(ws)
                db.update_company(ws["id"], last_reviews_refresh=today.isoformat())
        except Exception as e:
            print("Daily job failed for", ws.get("business"), e)
            r["error"] = str(e)[:200]
        report.append(r)
    return {"companies": len(report), "results": report}
