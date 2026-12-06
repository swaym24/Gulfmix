"""Reading appointment exports from booking apps (one row per appointment) into GulfMix's format."""
import csv
import io
import re
from datetime import datetime, time
from typing import Optional

from .noshow import customer_key

ALIASES = {
    "start": {"start", "start time", "starts", "appointment", "appointment date", "appointment time", "appointmentday",
              "date", "scheduled for", "date and time", "datetime", "visit date", "booking time", "slot"},
    "time": {"time", "start hour", "hour"},
    "booked": {"booked", "booked on", "booked at", "booking date", "created", "created at", "created on", "date created",
               "scheduledday", "scheduled day", "made on"},
    "status": {"status", "appointment status", "state", "outcome", "attended", "showed up", "no show", "no-show", "noshow", "no_show"},
    "service": {"service", "services", "treatment", "service name", "appointment type", "type", "procedure"},
    "staff": {"staff", "employee", "team member", "stylist", "therapist", "doctor", "provider", "practitioner", "with"},
    "branch": {"branch", "location", "outlet", "store", "clinic", "site"},
    "customer": {"customer", "client", "client name", "customer name", "patient", "patientid", "patient id", "phone",
                 "mobile", "email", "client id", "customer id", "client email", "client phone"},
    "price": {"price", "amount", "total", "value", "fee", "cost", "sale"},
}


def _norm(h: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[_\-]", " ", h.strip().lower())).strip()


def status_of(raw: str, column: str, start: datetime, today) -> Optional[str]:
    v = raw.strip().lower()
    if column in ("no show", "noshow", "no_show"):                 # a yes/no "No-show" column (like the Kaggle dataset)
        return "no_show" if v in ("yes", "y", "true", "1") else "completed" if v in ("no", "n", "false", "0") else None
    if column in ("attended", "showed up"):
        return "completed" if v in ("yes", "y", "true", "1") else "no_show" if v in ("no", "n", "false", "0") else None
    if "no" in v and "show" in v or v in ("dna", "did not attend", "missed", "absent"):
        return "no_show"
    if "cancel" in v:
        return "cancelled"
    if any(w in v for w in ("complete", "done", "attended", "arrived", "checked out", "checked in", "showed", "paid", "finished")):
        return "completed"
    if any(w in v for w in ("book", "confirm", "schedul", "pending", "new", "upcoming", "reserved")) or not v:
        return "booked" if start.date() >= today else None
    return None


def _when(value: str, extra_time: str = "") -> Optional[datetime]:
    v = value.strip().replace("Z", "")
    if extra_time:
        v = f"{v.split('T')[0].split(' ')[0]} {extra_time.strip()}"
    try:
        return datetime.fromisoformat(v.replace("T", " ")[:19]).replace(tzinfo=None)
    except ValueError:
        pass
    for fmt in ("%d/%m/%Y %H:%M", "%d/%m/%Y %I:%M %p", "%d/%m/%Y", "%d-%m-%Y %H:%M", "%d-%m-%Y", "%Y/%m/%d %H:%M",
                "%d %b %Y %H:%M", "%d %b %Y %I:%M %p", "%d %b %Y", "%b %d, %Y %I:%M %p", "%b %d, %Y", "%m/%d/%Y %I:%M %p"):
        try:
            return datetime.strptime(v, fmt)
        except ValueError:
            continue
    return None


def parse(raw: str, today) -> dict:
    rows = [r for r in csv.reader(io.StringIO(raw)) if any(c.strip() for c in r)]
    if len(rows) < 2:
        raise ValueError("That file has no appointments. It needs a header row and at least one appointment.")
    header = [_norm(h) for h in rows[0]]
    col = {f: next((i for i, h in enumerate(header) if h in names), None) for f, names in ALIASES.items()}
    if col["start"] is None:
        raise ValueError(f"Couldn't find the appointment date. Your columns: {', '.join(rows[0])}. Name it 'date' or 'start'.")
    if col["status"] is None:
        raise ValueError(f"Couldn't find a status column (completed, no-show, cancelled). Your columns: {', '.join(rows[0])}.")
    status_col = header[col["status"]]
    out, skipped = [], 0
    for r in rows[1:]:
        get = lambda f: r[col[f]].strip() if col[f] is not None and col[f] < len(r) else ""
        start = _when(get("start"), get("time"))
        if not start:
            skipped += 1
            continue
        status = status_of(get("status"), status_col, start, today)
        if not status:
            skipped += 1
            continue
        booked = _when(get("booked")) if get("booked") else None
        if booked and start.time() == time(0) and booked.date() == start.date():
            booked = booked.replace(hour=0, minute=0)          # date-only appointments booked the same day
        price = None
        if get("price"):
            try:
                price = float(re.sub(r"[^\d.\-]", "", get("price")) or "nan")
                price = price if price == price else None
            except ValueError:
                price = None
        out.append({"start": start, "booked": booked, "status": status, "service": get("service")[:80],
                    "staff": get("staff")[:80], "branch": get("branch")[:120], "customer": customer_key(get("customer")),
                    "price": price})
    if not out:
        raise ValueError("No rows had a readable date and status.")
    return {"rows": out, "skipped": skipped, "columns": {f: (rows[0][i] if i is not None else None) for f, i in col.items()}}
