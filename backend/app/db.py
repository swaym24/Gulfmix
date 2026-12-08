"""Database: saves each business's analysed reviews so they can see history and trends.

DATABASE_URL:
  - empty (local)  -> a file called gulfmix.db (SQLite), nothing to install
  - Neon Postgres  -> paste the connection string from neon.tech, e.g.
                      postgresql://user:password@ep-xxx.aws.neon.tech/neondb?sslmode=require

Privacy without logins: each business gets a private workspace key (stored in their browser).
Only someone with that key can read or delete that business's saved reviews.
"""
from typing import Optional
import os
import re
from collections import defaultdict
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import (Column, Date, DateTime, Float, ForeignKey, Integer, MetaData, String, Table, Text, UniqueConstraint,
                        create_engine, delete, func, insert, select)

meta = MetaData()

workspaces = Table(
    "workspaces", meta,
    Column("id", Integer, primary_key=True),
    Column("key", String(64), unique=True, nullable=False, index=True),
    Column("business", String(120), nullable=False, default=""),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("business_type", String(40), nullable=False, default=""),   # restaurant, retail, clothing, hotel, services, private
    Column("currency", String(3), nullable=False, default="AED"),
    Column("branches", Text, nullable=False, default="[]"),          # JSON list of {"name", "area"}
    Column("review_sources", Text, nullable=False, default="[]"),    # JSON list, e.g. ["google", "upload"]
    Column("setup_done", Integer, nullable=False, default=0),
    Column("bookings", Integer, nullable=False, default=0),          # 1 = takes appointments or bookings
    Column("notify_weekly", Integer, nullable=False, default=1),     # email the weekly report every Monday
    Column("notify_alerts", Integer, nullable=False, default=1),     # email when a day's sales are unusual
    Column("last_weekly_sent", String(10), nullable=False, default=""),
    Column("last_alert_day", String(10), nullable=False, default=""),
    Column("last_reviews_refresh", String(10), nullable=False, default=""),
    Column("targets", Text, nullable=False, default="{}"),           # {"2026-12": 550000, "2026-12|JLT": 300000}
)
users = Table(
    "users", meta,
    Column("id", Integer, primary_key=True),
    Column("google_sub", String(64), unique=True, nullable=False, index=True),
    Column("email", String(200), nullable=False, index=True),
    Column("name", String(200), nullable=False, default=""),
    Column("picture", String(500), nullable=False, default=""),
    Column("created_at", DateTime(timezone=True), nullable=False),
)
members = Table(
    "members", meta,
    Column("id", Integer, primary_key=True),
    Column("workspace_id", Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("user_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("role", String(20), nullable=False, default="staff"),     # owner or staff
    Column("created_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("workspace_id", "user_id", name="uq_member"),
)
invites = Table(
    "invites", meta,
    Column("id", Integer, primary_key=True),
    Column("workspace_id", Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("email", String(200), nullable=False, index=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
)
email_codes = Table(
    "email_codes", meta,
    Column("id", Integer, primary_key=True),
    Column("email", String(200), nullable=False, index=True),
    Column("code_hash", String(64), nullable=False),            # only a hash of the 6-digit code is stored
    Column("attempts", Integer, nullable=False, default=0),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False),
)
sessions = Table(
    "sessions", meta,
    Column("token_hash", String(64), primary_key=True),             # we only keep a hash of the session token
    Column("user_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False),
)
uploads = Table(
    "uploads", meta,
    Column("id", Integer, primary_key=True),
    Column("workspace_id", Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("label", String(200), nullable=False, default=""),
    Column("owner", String(120), nullable=False, default=""),   # "" = my business, otherwise a competitor's name
    Column("branch", String(120), nullable=False, default=""),  # e.g. "JLT" when the reviews are for one branch
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("total", Integer, nullable=False),
    Column("negative", Integer, nullable=False),
    Column("neutral", Integer, nullable=False),
    Column("positive", Integer, nullable=False),
)
reviews = Table(
    "reviews", meta,
    Column("id", Integer, primary_key=True),
    Column("upload_id", Integer, ForeignKey("uploads.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("text", Text, nullable=False),
    Column("sentiment", String(16), nullable=False),
    Column("confidence", Float, nullable=False),
    Column("style", String(16), nullable=False),
    Column("topic", String(40), nullable=False),
    Column("review_date", Date, nullable=True),                 # when the customer wrote it (for trends next to sales)
    Column("replied", Integer, nullable=True),                  # 1 = the business replied, 0 = not yet, empty = unknown
    # a person checked this review: `sentiment` then holds their answer and `model_sentiment` what the model said,
    # so every count uses the right answer and we can measure the model on real reviews
    Column("model_sentiment", String(16), nullable=True),
    Column("checked_at", DateTime, nullable=True),
)
sales = Table(
    "sales", meta,
    Column("id", Integer, primary_key=True),
    Column("workspace_id", Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("day", Date, nullable=False),
    Column("branch", String(120), nullable=False, default=""),
    Column("channel", String(40), nullable=False, default=""),   # e.g. dine-in, delivery, takeaway ("" = all)
    Column("amount", Float, nullable=False),                    # money in the workspace currency (AED by default)
    Column("orders", Integer, nullable=True),
    Column("source", String(40), nullable=False, default="upload"),
    UniqueConstraint("workspace_id", "day", "branch", "channel", name="uq_sales_day"),
)
product_sales = Table(
    "product_sales", meta,
    Column("id", Integer, primary_key=True),
    Column("workspace_id", Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("day", Date, nullable=False),
    Column("branch", String(120), nullable=False, default=""),
    Column("product", String(120), nullable=False),
    Column("quantity", Float, nullable=True),
    Column("amount", Float, nullable=False),
    UniqueConstraint("workspace_id", "day", "branch", "product", name="uq_product_day"),
)
bookings = Table(
    "bookings", meta,
    Column("id", Integer, primary_key=True),
    Column("workspace_id", Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("fingerprint", String(32), nullable=False),           # same appointment uploaded twice = same fingerprint
    Column("start_at", DateTime, nullable=False),                 # local time of the appointment
    Column("booked_at", DateTime, nullable=True),                 # when it was booked, if the export has it
    Column("status", String(20), nullable=False),                 # completed, no_show, cancelled, booked
    Column("service", String(80), nullable=False, default=""),
    Column("staff", String(80), nullable=False, default=""),
    Column("branch", String(120), nullable=False, default=""),
    Column("customer", String(16), nullable=False, default=""),   # a hash, never the name or phone number
    Column("price", Float, nullable=True),
    Column("source", String(20), nullable=False, default="upload"),   # upload, manual, sample
    UniqueConstraint("workspace_id", "fingerprint", name="uq_booking"),
)
integrations = Table(
    "integrations", meta,
    Column("id", Integer, primary_key=True),
    Column("workspace_id", Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("provider", String(40), nullable=False),            # "foodics"
    Column("state", String(64), nullable=True, index=True),    # one-time value while connecting
    Column("access_token", Text, nullable=True),
    Column("status", String(20), nullable=False, default="pending"),
    Column("last_sync", DateTime(timezone=True), nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
)
searches = Table(
    "searches", meta,
    Column("id", Integer, primary_key=True),
    Column("workspace_id", Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("name", String(120), nullable=False),
    Column("address", String(300), nullable=False, default=""),
    Column("created_at", DateTime(timezone=True), nullable=False),
)


def _url():
    url = os.getenv("DATABASE_URL", "").strip() or "sqlite:///gulfmix.db"
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


URL = _url()
IS_SQLITE = URL.startswith("sqlite")
engine = create_engine(URL, pool_pre_ping=True, pool_recycle=300,
                       connect_args={"check_same_thread": False} if IS_SQLITE else {"connect_timeout": 10})
if IS_SQLITE:
    from sqlalchemy import event

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _):
        dbapi_conn.execute("PRAGMA foreign_keys=ON")


def init():
    meta.create_all(engine)
    # older databases: add the "owner" column if it's missing
    from sqlalchemy import inspect, text
    cols = {c["name"] for c in inspect(engine).get_columns("uploads")}
    with engine.begin() as c:
        if "owner" not in cols:
            c.execute(text("ALTER TABLE uploads ADD COLUMN owner VARCHAR(120) NOT NULL DEFAULT ''"))
        if "branch" not in cols:
            c.execute(text("ALTER TABLE uploads ADD COLUMN branch VARCHAR(120) NOT NULL DEFAULT ''"))
    rcols = {c["name"] for c in inspect(engine).get_columns("reviews")}
    with engine.begin() as c:
        if "review_date" not in rcols:
            c.execute(text("ALTER TABLE reviews ADD COLUMN review_date DATE"))
        if "replied" not in rcols:
            c.execute(text("ALTER TABLE reviews ADD COLUMN replied INTEGER"))
        if "model_sentiment" not in rcols:
            c.execute(text("ALTER TABLE reviews ADD COLUMN model_sentiment VARCHAR(16)"))
        if "checked_at" not in rcols:
            c.execute(text("ALTER TABLE reviews ADD COLUMN checked_at TIMESTAMP"))
    wcols = {c["name"] for c in inspect(engine).get_columns("workspaces")}
    adds = {"business_type": "VARCHAR(40) NOT NULL DEFAULT ''", "currency": "VARCHAR(3) NOT NULL DEFAULT 'AED'",
            "branches": "TEXT NOT NULL DEFAULT '[]'", "review_sources": "TEXT NOT NULL DEFAULT '[]'",
            "setup_done": "INTEGER NOT NULL DEFAULT 0", "bookings": "INTEGER NOT NULL DEFAULT 0",
            "notify_weekly": "INTEGER NOT NULL DEFAULT 1", "notify_alerts": "INTEGER NOT NULL DEFAULT 1",
            "last_weekly_sent": "VARCHAR(10) NOT NULL DEFAULT ''", "last_alert_day": "VARCHAR(10) NOT NULL DEFAULT ''",
            "last_reviews_refresh": "VARCHAR(10) NOT NULL DEFAULT ''", "targets": "TEXT NOT NULL DEFAULT '{}'"}
    with engine.begin() as c:
        for col, ddl in adds.items():
            if col not in wcols:
                c.execute(text(f"ALTER TABLE workspaces ADD COLUMN {col} {ddl}"))


def kind():
    return "sqlite" if IS_SQLITE else "postgres"


def _now():
    return datetime.now(timezone.utc)


def create_workspace(business: str = "") -> dict:
    key = secrets.token_urlsafe(24)
    with engine.begin() as c:
        c.execute(insert(workspaces).values(key=key, business=business[:120], created_at=_now()))
    return {"key": key, "business": business}


def delete_old_demos(hours: int = 24) -> int:
    """Demo companies are one copy per visitor. Delete copies older than a day (nobody signs in to a demo), so the
    free database doesn't fill up. A company with members is never touched."""
    from datetime import timedelta
    cutoff = _now() - timedelta(hours=hours)
    with engine.begin() as c:
        ids = [r[0] for r in c.execute(select(workspaces.c.id).where(
            workspaces.c.business.like("Demo:%"), workspaces.c.created_at < cutoff,
            ~workspaces.c.id.in_(select(members.c.workspace_id))))]
    delete_workspaces(ids)
    return len(ids)


def delete_workspaces(ids: list) -> None:
    """Remove companies and everything saved for them (only used for demo copies)."""
    with engine.begin() as c:
        for i in range(0, len(ids), 200):
            chunk = ids[i:i + 200]
            c.execute(delete(reviews).where(reviews.c.upload_id.in_(select(uploads.c.id).where(uploads.c.workspace_id.in_(chunk)))))
            for t in (uploads, sales, product_sales, bookings, integrations, searches, invites):
                c.execute(delete(t).where(t.c.workspace_id.in_(chunk)))
            c.execute(delete(workspaces).where(workspaces.c.id.in_(chunk)))


def get_workspace(key: str):
    if not key:
        return None
    with engine.connect() as c:
        row = c.execute(select(workspaces).where(workspaces.c.key == key)).mappings().first()
    return dict(row) if row else None


def rename_workspace(ws_id: int, business: str):
    with engine.begin() as c:
        c.execute(workspaces.update().where(workspaces.c.id == ws_id).values(business=business[:120]))


def _as_date(v):
    if not v:
        return None
    if hasattr(v, "year") and not isinstance(v, str):
        return v if not hasattr(v, "date") else v.date()
    from datetime import date as _d
    try:
        return _d.fromisoformat(str(v).strip()[:10])
    except ValueError:
        return None


def save_upload(ws_id: int, label: str, batch: dict, owner: str = "", branch: str = "") -> int:
    counts = batch["sentiment_counts"]
    with engine.begin() as c:
        upload_id = c.execute(insert(uploads).values(
            workspace_id=ws_id, label=label[:200], owner=owner.strip()[:120], branch=branch.strip()[:120],
            created_at=_now(), total=batch["total"],
            negative=counts.get("negative", 0), neutral=counts.get("neutral", 0), positive=counts.get("positive", 0),
        ).returning(uploads.c.id)).scalar_one()
        c.execute(insert(reviews), [
            {"upload_id": upload_id, "text": r["text"], "sentiment": r["sentiment"], "confidence": r["confidence"],
             "style": r["style"], "topic": r["topic"], "review_date": _as_date(r.get("date")),
             "replied": (None if r.get("replied") is None else int(bool(r["replied"])))} for r in batch["rows"]
        ])
    return upload_id


def list_uploads(ws_id: int) -> list[dict]:
    with engine.connect() as c:
        rows = c.execute(select(uploads).where(uploads.c.workspace_id == ws_id)
                         .order_by(uploads.c.created_at.desc())).mappings().all()
    return [{**dict(r), "created_at": r["created_at"].isoformat()} for r in rows]


def get_upload_rows(ws_id: int, upload_id: int):
    with engine.connect() as c:
        up = c.execute(select(uploads).where(uploads.c.id == upload_id, uploads.c.workspace_id == ws_id)).mappings().first()
        if not up:
            return None, []
        rows = c.execute(select(reviews).where(reviews.c.upload_id == upload_id).order_by(reviews.c.id)).mappings().all()
    return {**dict(up), "created_at": up["created_at"].isoformat()}, [dict(r) for r in rows]


def delete_upload(ws_id: int, upload_id: int) -> bool:
    with engine.begin() as c:
        c.execute(delete(reviews).where(reviews.c.upload_id.in_(
            select(uploads.c.id).where(uploads.c.id == upload_id, uploads.c.workspace_id == ws_id))))
        res = c.execute(delete(uploads).where(uploads.c.id == upload_id, uploads.c.workspace_id == ws_id))
    return res.rowcount > 0


def topic_trend(ws_id: int, my_name: str = "") -> list[dict]:
    """Feeling per topic across my business's saved uploads."""
    with engine.connect() as c:
        rows = c.execute(
            select(reviews.c.topic, reviews.c.sentiment, func.count().label("n"))
            .select_from(reviews.join(uploads, reviews.c.upload_id == uploads.c.id))
            .where(uploads.c.workspace_id == ws_id,
                   func.lower(uploads.c.owner).in_(["", my_name.strip().lower()]))   # my business only
            .group_by(reviews.c.topic, reviews.c.sentiment)
        ).all()
    out = {}
    for topic, sentiment, n in rows:
        d = out.setdefault(topic, {"topic": topic, "negative": 0, "neutral": 0, "positive": 0})
        d[sentiment] = n
    return sorted(out.values(), key=lambda d: -(d["negative"] + d["neutral"] + d["positive"]))


def compare(ws_id: int) -> list[dict]:
    """Per business (mine + each competitor): totals, negative share and the most complained-about topic."""
    with engine.connect() as c:
        rows = c.execute(
            select(uploads.c.owner, reviews.c.topic, reviews.c.sentiment, func.count().label("n"))
            .select_from(reviews.join(uploads, reviews.c.upload_id == uploads.c.id))
            .where(uploads.c.workspace_id == ws_id)
            .group_by(uploads.c.owner, reviews.c.topic, reviews.c.sentiment)
        ).all()
    out = {}
    for owner, topic, sentiment, n in rows:
        d = out.setdefault(owner, {"owner": owner, "total": 0, "negative": 0, "neutral": 0, "positive": 0, "neg_by_topic": {}})
        d["total"] += n
        d[sentiment] += n
        if sentiment == "negative":
            d["neg_by_topic"][topic] = d["neg_by_topic"].get(topic, 0) + n
    result = []
    for d in out.values():
        top = max(d["neg_by_topic"].items(), key=lambda kv: kv[1])[0] if d["neg_by_topic"] else None
        result.append({k: v for k, v in d.items() if k != "neg_by_topic"} | {"top_complaint": top})
    return sorted(result, key=lambda d: (d["owner"] != "", d["owner"].lower()))


def search_reviews(ws_id: int, q: str = "", owner: Optional[str] = None, sentiment: Optional[str] = None,
                   limit: int = 200) -> list[dict]:
    """Search saved reviews (mine and competitors') by words, business and feeling."""
    stmt = (select(reviews.c.text, reviews.c.sentiment, reviews.c.confidence, reviews.c.style, reviews.c.topic,
                   uploads.c.owner, uploads.c.created_at)
            .select_from(reviews.join(uploads, reviews.c.upload_id == uploads.c.id))
            .where(uploads.c.workspace_id == ws_id))
    if q.strip():
        stmt = stmt.where(reviews.c.text.ilike(f"%{q.strip()}%"))
    if owner is not None:
        stmt = stmt.where(uploads.c.owner == owner)
    if sentiment in ("negative", "neutral", "positive"):
        stmt = stmt.where(reviews.c.sentiment == sentiment)
    stmt = stmt.order_by(uploads.c.created_at.desc(), reviews.c.id).limit(limit)
    with engine.connect() as c:
        rows = c.execute(stmt).mappings().all()
    return [{**dict(r), "created_at": r["created_at"].isoformat()} for r in rows]


def save_search(ws_id: int, name: str, address: str = "") -> dict:
    """Remember a business looked up from the header search. Searching it again moves it to the top."""
    name, address = name.strip()[:120], address.strip()[:300]
    with engine.begin() as c:
        c.execute(delete(searches).where(searches.c.workspace_id == ws_id, func.lower(searches.c.name) == name.lower()))
        new_id = c.execute(insert(searches).values(workspace_id=ws_id, name=name, address=address,
                                                   created_at=_now())).inserted_primary_key[0]
    return {"id": new_id, "name": name, "address": address}


def list_searches(ws_id: int, limit: int = 50) -> list[dict]:
    with engine.connect() as c:
        rows = c.execute(select(searches).where(searches.c.workspace_id == ws_id)
                         .order_by(searches.c.created_at.desc()).limit(limit)).mappings().all()
    return [{"id": r["id"], "name": r["name"], "address": r["address"],
             "created_at": r["created_at"].isoformat()} for r in rows]


def delete_search(ws_id: int, search_id: int) -> bool:
    with engine.begin() as c:
        n = c.execute(delete(searches).where(searches.c.workspace_id == ws_id, searches.c.id == search_id)).rowcount
    return n > 0


def delete_uploads_with_label(ws_id: int, label: str) -> int:
    """Used before saving fresh Google reviews, so 'Analyse again' replaces the old result instead of doubling it."""
    with engine.begin() as c:
        return c.execute(delete(uploads).where(uploads.c.workspace_id == ws_id, uploads.c.label == label)).rowcount


# ---------- sales ----------

def upsert_sales(ws_id: int, rows: list, source: str = "upload") -> int:
    """Save daily sales. A row for the same day, branch and channel replaces the old one, so re-uploading is safe."""
    if not rows:
        return 0
    from sqlalchemy import tuple_
    keys = list({(r["day"], r["branch"][:120], r["channel"][:40]) for r in rows})
    with engine.begin() as c:
        # one delete per 500 rows instead of one per row: a remote database (Neon) answers in seconds, not minutes
        for i in range(0, len(keys), 500):
            c.execute(delete(sales).where(sales.c.workspace_id == ws_id,
                                          tuple_(sales.c.day, sales.c.branch, sales.c.channel).in_(keys[i:i + 500])))
        c.execute(insert(sales), [{"workspace_id": ws_id, "day": r["day"], "branch": r["branch"][:120],
                                   "channel": r["channel"][:40], "amount": float(r["amount"]),
                                   "orders": r.get("orders"), "source": source} for r in rows])
    return len(rows)


def sales_rows(ws_id: int) -> list:
    with engine.connect() as c:
        rows = c.execute(select(sales.c.day, sales.c.branch, sales.c.channel, sales.c.amount, sales.c.orders, sales.c.source)
                         .where(sales.c.workspace_id == ws_id).order_by(sales.c.day)).mappings().all()
    return [dict(r) for r in rows]


def clear_sales(ws_id: int) -> int:
    with engine.begin() as c:
        c.execute(delete(product_sales).where(product_sales.c.workspace_id == ws_id))
        return c.execute(delete(sales).where(sales.c.workspace_id == ws_id)).rowcount


def _fingerprint(r: dict, source: str) -> str:
    import hashlib
    key = "|".join(str(r.get(k) or "") for k in ("start", "customer", "service", "staff", "branch"))
    return hashlib.md5(f"{source}|{key}|{r.get('n', '')}".encode()).hexdigest()


def upsert_bookings(ws_id: int, rows: list, source: str = "upload") -> dict:
    """Save appointments. The same appointment uploaded again updates its status (booked -> completed)."""
    if not rows:
        return {"added": 0, "updated": 0}
    seen, fresh = {}, []
    for r in rows:
        f = _fingerprint(r, source)
        if f in seen:                                 # two identical rows in one file: keep both, as different slots
            seen[f] += 1; f = _fingerprint({**r, "n": seen[f]}, source)
        else:
            seen[f] = 0
        fresh.append((f, r))
    with engine.begin() as c:
        have = {x[0] for x in c.execute(select(bookings.c.fingerprint).where(bookings.c.workspace_id == ws_id))}
        new = [{"workspace_id": ws_id, "fingerprint": f, "start_at": r["start"], "booked_at": r.get("booked"),
                "status": r["status"], "service": (r.get("service") or "")[:80], "staff": (r.get("staff") or "")[:80],
                "branch": (r.get("branch") or "")[:120], "customer": (r.get("customer") or "")[:16], "price": r.get("price"),
                "source": source} for f, r in fresh if f not in have]
        if new:
            c.execute(insert(bookings), new)
        updated = 0
        for f, r in fresh:
            if f in have:
                updated += c.execute(bookings.update().where(bookings.c.workspace_id == ws_id, bookings.c.fingerprint == f)
                                     .values(status=r["status"], price=r.get("price"))).rowcount
    return {"added": len(new), "updated": updated}


def replace_day_bookings(ws_id: int, day, branch: str, counts: dict) -> int:
    """For staff who count by hand: one day's appointments as numbers (completed, no-shows, cancelled)."""
    from datetime import datetime as _dt
    start = _dt(day.year, day.month, day.day)
    with engine.begin() as c:
        c.execute(delete(bookings).where(bookings.c.workspace_id == ws_id, bookings.c.source == "manual",
                                         bookings.c.branch == branch, bookings.c.start_at >= start,
                                         bookings.c.start_at < start + timedelta(days=1)))
    rows = [{"start": start, "status": st, "branch": branch, "n": i} for st, k in counts.items() for i in range(int(k))]
    for i, r in enumerate(rows):
        r["n"] = f"{r['status']}{i}"
    return upsert_bookings(ws_id, rows, "manual")["added"]


def booking_rows(ws_id: int) -> list:
    with engine.connect() as c:
        rows = c.execute(select(bookings.c.start_at, bookings.c.booked_at, bookings.c.status, bookings.c.service,
                                bookings.c.staff, bookings.c.branch, bookings.c.customer, bookings.c.price, bookings.c.source)
                         .where(bookings.c.workspace_id == ws_id).order_by(bookings.c.start_at)).all()
    return [{"start": r[0], "booked": r[1], "status": r[2], "service": r[3], "staff": r[4], "branch": r[5],
             "customer": r[6], "price": r[7], "source": r[8]} for r in rows]


def clear_bookings(ws_id: int) -> int:
    with engine.begin() as c:
        return c.execute(delete(bookings).where(bookings.c.workspace_id == ws_id)).rowcount


def my_dated_reviews(ws_id: int, my_name: str = "") -> list:
    """My own business's reviews that have a date: (day, branch, sentiment, topic)."""
    with engine.connect() as c:
        rows = c.execute(
            select(reviews.c.review_date, uploads.c.branch, reviews.c.sentiment, reviews.c.topic)
            .select_from(reviews.join(uploads, reviews.c.upload_id == uploads.c.id))
            .where(uploads.c.workspace_id == ws_id, reviews.c.review_date.isnot(None),
                   func.lower(uploads.c.owner).in_(["", my_name.strip().lower()]))
        ).all()
    return [{"day": r[0], "branch": r[1] or "", "sentiment": r[2], "topic": r[3]} for r in rows]


# ---------- connected systems (Foodics) ----------

def start_integration(ws_id: int, provider: str, state: str):
    with engine.begin() as c:
        c.execute(delete(integrations).where(integrations.c.workspace_id == ws_id, integrations.c.provider == provider,
                                             integrations.c.status == "pending"))
        c.execute(insert(integrations).values(workspace_id=ws_id, provider=provider, state=state, status="pending",
                                              created_at=_now()))


def finish_integration(provider: str, state: str, token: str):
    """Returns the workspace id the state belonged to, or None."""
    with engine.begin() as c:
        row = c.execute(select(integrations).where(integrations.c.provider == provider, integrations.c.state == state,
                                                   integrations.c.status == "pending")).mappings().first()
        if not row:
            return None
        c.execute(delete(integrations).where(integrations.c.workspace_id == row["workspace_id"],
                                             integrations.c.provider == provider, integrations.c.status == "connected"))
        c.execute(integrations.update().where(integrations.c.id == row["id"])
                  .values(access_token=token, status="connected", state=None))
        return row["workspace_id"]


def get_integration(ws_id: int, provider: str):
    with engine.connect() as c:
        row = c.execute(select(integrations).where(integrations.c.workspace_id == ws_id, integrations.c.provider == provider,
                                                   integrations.c.status == "connected")).mappings().first()
    return dict(row) if row else None


def mark_synced(ws_id: int, provider: str):
    with engine.begin() as c:
        c.execute(integrations.update().where(integrations.c.workspace_id == ws_id, integrations.c.provider == provider,
                                              integrations.c.status == "connected").values(last_sync=_now()))


def remove_integration(ws_id: int, provider: str):
    with engine.begin() as c:
        c.execute(delete(integrations).where(integrations.c.workspace_id == ws_id, integrations.c.provider == provider))


# ---------- company profile ----------

def company(ws: dict) -> dict:
    import json as _json
    return {"name": ws.get("business", ""), "business_type": ws.get("business_type") or "",
            "currency": ws.get("currency") or "AED", "branches": _json.loads(ws.get("branches") or "[]"),
            "review_sources": _json.loads(ws.get("review_sources") or "[]"), "setup_done": bool(ws.get("setup_done")),
            "bookings": bool(ws.get("bookings")), "notify_weekly": bool(ws.get("notify_weekly", 1)),
            "notify_alerts": bool(ws.get("notify_alerts", 1)), "targets": _json.loads(ws.get("targets") or "{}")}


def update_company(ws_id: int, **fields):
    import json as _json
    vals = {}
    if "name" in fields:
        vals["business"] = str(fields["name"]).strip()[:120]
    if "business_type" in fields:
        vals["business_type"] = str(fields["business_type"])[:40]
    if "currency" in fields:
        vals["currency"] = str(fields["currency"]).upper()[:3]
    if "branches" in fields:
        def one(b):
            out = {"name": str(b.get("name", "")).strip()[:120], "area": str(b.get("area", "")).strip()[:200]}
            place = b.get("place") or {}
            if place.get("name"):                      # the branch's Google listing, for fetching its reviews
                out["place"] = {"name": str(place["name"])[:160], "address": str(place.get("address", ""))[:240]}
            return out
        with engine.connect() as c:
            old = c.execute(select(workspaces.c.branches).where(workspaces.c.id == ws_id)).scalar() or "[]"
        linked = {b["name"]: b["place"] for b in _json.loads(old) if b.get("place")}
        clean = [one(b) for b in fields["branches"] if str(b.get("name", "")).strip()][:50]
        for b in clean:                                # saving branches again keeps their Google links
            if "place" not in b and b["name"] in linked:
                b["place"] = linked[b["name"]]
        vals["branches"] = _json.dumps(clean)
    if "review_sources" in fields:
        vals["review_sources"] = _json.dumps([str(x)[:30] for x in fields["review_sources"]][:10])
    if "setup_done" in fields:
        vals["setup_done"] = int(bool(fields["setup_done"]))
    if "bookings" in fields:
        vals["bookings"] = int(bool(fields["bookings"]))
    for f in ("notify_weekly", "notify_alerts"):
        if f in fields:
            vals[f] = int(bool(fields[f]))
    for f in ("last_weekly_sent", "last_alert_day", "last_reviews_refresh"):
        if f in fields:
            vals[f] = str(fields[f])[:10]
    if "targets" in fields:
        t = {}
        for k, v in (fields["targets"] or {}).items():
            try:
                if re.match(r"^\d{4}-\d{2}(\|.{1,120})?$", str(k)) and float(v) > 0:
                    t[str(k)] = round(float(v), 2)
            except (TypeError, ValueError):
                continue
        vals["targets"] = _json.dumps(dict(list(t.items())[-120:]))
    if vals:
        with engine.begin() as c:
            c.execute(workspaces.update().where(workspaces.c.id == ws_id).values(**vals))


def all_companies() -> list:
    """Every set-up company with its people's emails, for the scheduled emails."""
    with engine.connect() as c:
        rows = c.execute(select(workspaces).where(workspaces.c.setup_done == 1)).mappings().all()
        people = c.execute(select(members.c.workspace_id, users.c.email)
                           .select_from(members.join(users, members.c.user_id == users.c.id))).all()
    emails = defaultdict(list)
    for ws_id, email in people:
        emails[ws_id].append(email)
    return [{**dict(r), "emails": emails.get(r["id"], [])} for r in rows]


def upsert_products(ws_id: int, rows: list) -> int:
    """Sales by product: one row per day, branch and product (the same day uploaded again replaces it)."""
    if not rows:
        return 0
    from sqlalchemy import tuple_
    agg = defaultdict(lambda: [0.0, 0.0, False])
    for r in rows:
        k = (r["day"], (r.get("branch") or "")[:120], str(r["product"]).strip()[:120])
        agg[k][0] += float(r["amount"])
        if r.get("quantity") is not None:
            agg[k][1] += float(r["quantity"]); agg[k][2] = True
    keys = list(agg)
    with engine.begin() as c:
        for i in range(0, len(keys), 500):
            c.execute(delete(product_sales).where(product_sales.c.workspace_id == ws_id,
                      tuple_(product_sales.c.day, product_sales.c.branch, product_sales.c.product).in_(keys[i:i + 500])))
        c.execute(insert(product_sales), [{"workspace_id": ws_id, "day": d, "branch": b, "product": p, "amount": round(v[0], 2),
                                           "quantity": v[1] if v[2] else None} for (d, b, p), v in agg.items()])
    return len(agg)


def product_rows(ws_id: int) -> list:
    with engine.connect() as c:
        rows = c.execute(select(product_sales.c.day, product_sales.c.branch, product_sales.c.product, product_sales.c.quantity,
                                product_sales.c.amount).where(product_sales.c.workspace_id == ws_id)).all()
    return [{"day": r[0], "branch": r[1], "product": r[2], "quantity": r[3], "amount": r[4]} for r in rows]


def clear_products(ws_id: int):
    with engine.begin() as c:
        c.execute(delete(product_sales).where(product_sales.c.workspace_id == ws_id))


def park_test_reviews(ws_id: int) -> int:
    """Reviews saved before the company was set up were tests, not the company's own: file them under "Test reviews"."""
    with engine.begin() as c:
        r = c.execute(uploads.update().where(uploads.c.workspace_id == ws_id, uploads.c.owner == "",
                                             ~uploads.c.label.like("Sample%")).values(owner="Test reviews"))
        return r.rowcount or 0


def get_workspace_by_id(ws_id: int):
    with engine.connect() as c:
        row = c.execute(select(workspaces).where(workspaces.c.id == ws_id)).mappings().first()
    return dict(row) if row else None


def rotate_key(ws_id: int) -> str:
    """New private code for a company, e.g. after removing a staff member. Old code stops working."""
    key = secrets.token_urlsafe(24)
    with engine.begin() as c:
        c.execute(workspaces.update().where(workspaces.c.id == ws_id).values(key=key))
    return key


def my_reviews(ws_id: int, my_name: str = "") -> list:
    """All of my own company's saved reviews (any source), newest first, without duplicates."""
    with engine.connect() as c:
        rows = c.execute(
            select(reviews.c.id, reviews.c.text, reviews.c.sentiment, reviews.c.confidence, reviews.c.style, reviews.c.topic,
                   reviews.c.review_date, reviews.c.replied, uploads.c.branch, uploads.c.label, uploads.c.created_at,
                   reviews.c.checked_at, reviews.c.model_sentiment)
            .select_from(reviews.join(uploads, reviews.c.upload_id == uploads.c.id))
            .where(uploads.c.workspace_id == ws_id, func.lower(uploads.c.owner).in_(["", my_name.strip().lower()]))
            .order_by(uploads.c.created_at.desc(), reviews.c.id)
        ).mappings().all()
    seen, out = set(), []
    for r in rows:
        k = (r["text"].strip().lower(), r["review_date"], r["branch"])
        if k in seen:
            continue
        seen.add(k)
        out.append({"id": r["id"], "text": r["text"], "sentiment": r["sentiment"], "confidence": r["confidence"], "style": r["style"],
                    "topic": r["topic"], "date": r["review_date"].isoformat() if r["review_date"] else None,
                    "replied": None if r["replied"] is None else bool(r["replied"]), "branch": r["branch"] or "",
                    "checked": r["checked_at"] is not None, "model_sentiment": r["model_sentiment"],
                    "source": "Google" if "Google reviews" in r["label"] else ("Sample" if r["label"].startswith("Sample") else r["label"])})
    out.sort(key=lambda x: x["date"] or "", reverse=True)
    return out


# ---------- people: Google sign-in, staff, sessions ----------

def upsert_user(sub: str, email: str, name: str = "", picture: str = "") -> dict:
    """One person per email, whether they sign in with Google or with an emailed code."""
    email = email.strip().lower()
    with engine.begin() as c:
        row = c.execute(select(users).where(users.c.google_sub == sub)).mappings().first()
        if not row:
            row = c.execute(select(users).where(func.lower(users.c.email) == email)).mappings().first()
            if row and sub.startswith("email:"):
                sub = row["google_sub"]                      # keep their Google link
            if row and not sub.startswith("email:") and row["google_sub"].startswith("email:"):
                c.execute(users.update().where(users.c.id == row["id"]).values(google_sub=sub))
        if row and not name:
            name = row["name"]
        if row and not picture:
            picture = row["picture"]
        if row:
            c.execute(users.update().where(users.c.id == row["id"]).values(email=email, name=name[:200], picture=picture[:500]))
            uid = row["id"]
        else:
            uid = c.execute(insert(users).values(google_sub=sub, email=email.lower(), name=name[:200], picture=picture[:500],
                                                 created_at=_now()).returning(users.c.id)).scalar_one()
    return {"id": uid, "email": email.lower(), "name": name, "picture": picture}


def memberships(user_id: int) -> list:
    with engine.connect() as c:
        rows = c.execute(select(members.c.role, workspaces.c.id, workspaces.c.key, workspaces.c.business)
                         .select_from(members.join(workspaces, members.c.workspace_id == workspaces.c.id))
                         .where(members.c.user_id == user_id).order_by(members.c.id)).mappings().all()
    return [{"role": r["role"], "workspace_id": r["id"], "key": r["key"], "name": r["business"]} for r in rows]


def member_count(ws_id: int) -> int:
    with engine.connect() as c:
        return c.execute(select(func.count()).select_from(members).where(members.c.workspace_id == ws_id)).scalar_one()


def add_member(ws_id: int, user_id: int, role: str = "staff"):
    with engine.begin() as c:
        exists = c.execute(select(members.c.id).where(members.c.workspace_id == ws_id, members.c.user_id == user_id)).first()
        if not exists:
            c.execute(insert(members).values(workspace_id=ws_id, user_id=user_id, role=role, created_at=_now()))


def role_of(ws_id: int, user_id: int):
    with engine.connect() as c:
        r = c.execute(select(members.c.role).where(members.c.workspace_id == ws_id, members.c.user_id == user_id)).first()
    return r[0] if r else None


def list_members(ws_id: int) -> dict:
    with engine.connect() as c:
        people = c.execute(select(users.c.id, users.c.email, users.c.name, members.c.role)
                           .select_from(members.join(users, members.c.user_id == users.c.id))
                           .where(members.c.workspace_id == ws_id).order_by(members.c.id)).mappings().all()
        inv = c.execute(select(invites.c.id, invites.c.email).where(invites.c.workspace_id == ws_id)).mappings().all()
    return {"members": [dict(p) for p in people], "invites": [dict(i) for i in inv]}


def add_invite(ws_id: int, email: str):
    email = email.strip().lower()
    with engine.begin() as c:
        c.execute(delete(invites).where(invites.c.workspace_id == ws_id, invites.c.email == email))
        c.execute(insert(invites).values(workspace_id=ws_id, email=email, created_at=_now()))


def remove_invite(ws_id: int, invite_id: int):
    with engine.begin() as c:
        c.execute(delete(invites).where(invites.c.workspace_id == ws_id, invites.c.id == invite_id))


def take_invites(email: str) -> list:
    """Workspaces that invited this email; the invites are used up."""
    email = email.strip().lower()
    with engine.begin() as c:
        rows = c.execute(select(invites.c.workspace_id).where(invites.c.email == email)).all()
        c.execute(delete(invites).where(invites.c.email == email))
    return [r[0] for r in rows]


def remove_member(ws_id: int, user_id: int):
    with engine.begin() as c:
        c.execute(delete(members).where(members.c.workspace_id == ws_id, members.c.user_id == user_id))


def _hash(token: str) -> str:
    import hashlib
    return hashlib.sha256(token.encode()).hexdigest()


def new_session(user_id: int, days: int = 30) -> str:
    from datetime import timedelta as _td
    token = secrets.token_urlsafe(32)
    with engine.begin() as c:
        c.execute(insert(sessions).values(token_hash=_hash(token), user_id=user_id, created_at=_now(),
                                          expires_at=_now() + _td(days=days)))
    return token


def session_user(token: str):
    if not token:
        return None
    with engine.connect() as c:
        row = c.execute(select(users, sessions.c.expires_at)
                        .select_from(sessions.join(users, sessions.c.user_id == users.c.id))
                        .where(sessions.c.token_hash == _hash(token))).mappings().first()
    if not row:
        return None
    exp = row["expires_at"]
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < _now():
        return None
    return {"id": row["id"], "email": row["email"], "name": row["name"], "picture": row["picture"]}


def end_session(token: str):
    with engine.begin() as c:
        c.execute(delete(sessions).where(sessions.c.token_hash == _hash(token)))


def check_review(ws_id: Optional[int], review_id: int, sentiment: str):
    """A person says what this review really is. Keeps the model's first answer for measuring it.
    ws_id None: any company (GulfMix staff labelling)."""
    with engine.begin() as c:
        cond = [reviews.c.id == review_id]
        if ws_id is not None:
            cond.append(reviews.c.upload_id.in_(select(uploads.c.id).where(uploads.c.workspace_id == ws_id)))
        row = c.execute(select(reviews.c.sentiment, reviews.c.model_sentiment).where(*cond)).first()
        if not row:
            return None
        model = row[1] or row[0]
        c.execute(reviews.update().where(reviews.c.id == review_id).values(
            sentiment=sentiment, model_sentiment=model, checked_at=_now()))
    return {"model_sentiment": model, "sentiment": sentiment}


def checked_reviews(ws_id: Optional[int] = None) -> list:
    """Reviews a person checked: the text, the right answer and what the model said. All companies when ws_id is None
    (demo copies left out, since their reviews are sample text)."""
    stmt = (select(reviews.c.text, reviews.c.sentiment, reviews.c.model_sentiment, reviews.c.style, reviews.c.topic,
                   reviews.c.checked_at, uploads.c.workspace_id)
            .select_from(reviews.join(uploads, reviews.c.upload_id == uploads.c.id)
                         .join(workspaces, uploads.c.workspace_id == workspaces.c.id))
            .where(reviews.c.checked_at.is_not(None)))
    stmt = (stmt.where(uploads.c.workspace_id == ws_id) if ws_id is not None
            else stmt.where(~workspaces.c.business.like("Demo:%"), ~uploads.c.label.like("Sample%")))
    with engine.connect() as c:
        rows = c.execute(stmt.order_by(reviews.c.checked_at)).mappings().all()
    seen, out = set(), []
    for r in rows:                                    # the same text checked twice: keep the latest answer
        k = (r["workspace_id"], r["text"].strip().lower())
        if k in seen:
            out = [o for o in out if (o["_k"]) != k]
        seen.add(k)
        out.append({"_k": k, "text": r["text"], "sentiment": r["sentiment"], "model_sentiment": r["model_sentiment"] or r["sentiment"],
                    "style": r["style"], "topic": r["topic"], "checked_at": r["checked_at"]})
    for o in out:
        o.pop("_k")
    return out


def label_queue(limit: int = 20) -> list:
    """Unchecked reviews from real client companies (no demo copies, no sample data), random, one per text,
    Arabizi/Arabic/mixed first."""
    with engine.connect() as c:
        done = {t.strip().lower() for (t,) in c.execute(select(reviews.c.text).where(reviews.c.checked_at.is_not(None)))}
        rows = c.execute(
            select(reviews.c.id, reviews.c.text, reviews.c.style, reviews.c.topic)
            .select_from(reviews.join(uploads, reviews.c.upload_id == uploads.c.id).join(workspaces, uploads.c.workspace_id == workspaces.c.id))
            .where(reviews.c.checked_at.is_(None), ~workspaces.c.business.like("Demo:%"), ~uploads.c.label.like("Sample%"))
            .order_by(func.random()).limit(limit * 6)).mappings().all()
    seen, out = set(), []
    for r in sorted(rows, key=lambda r: r["style"] == "english"):
        k = r["text"].strip().lower()
        if k in seen or k in done:
            continue
        seen.add(k)
        out.append(dict(r))
        if len(out) >= limit:
            break
    return out


def set_replied(ws_id: int, review_id: int, replied: bool) -> bool:
    with engine.begin() as c:
        n = c.execute(reviews.update().where(reviews.c.id == review_id, reviews.c.upload_id.in_(
            select(uploads.c.id).where(uploads.c.workspace_id == ws_id))).values(replied=int(replied))).rowcount
    return n > 0


# ---------- sign in with an emailed code ----------

def _aware(dt):
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def codes_sent_recently(email: str, minutes: int) -> list:
    from datetime import timedelta as _td
    with engine.connect() as c:
        rows = c.execute(select(email_codes.c.created_at).where(email_codes.c.email == email.lower())
                         .order_by(email_codes.c.created_at.desc())).all()
    since = _now() - _td(minutes=minutes)
    return [_aware(r[0]) for r in rows if _aware(r[0]) > since]


def save_code(email: str, code: str, minutes: int = 10):
    from datetime import timedelta as _td
    email = email.lower()
    with engine.begin() as c:
        c.execute(delete(email_codes).where(email_codes.c.expires_at < _now()))
        c.execute(insert(email_codes).values(email=email, code_hash=_hash(f"{email}:{code}"), attempts=0,
                                             created_at=_now(), expires_at=_now() + _td(minutes=minutes)))


def check_code(email: str, code: str) -> str:
    """'ok', 'wrong', 'expired' or 'locked'. A code works once; 5 wrong tries lock it."""
    email = email.lower()
    with engine.begin() as c:
        row = c.execute(select(email_codes).where(email_codes.c.email == email)
                        .order_by(email_codes.c.created_at.desc())).mappings().first()
        if not row or _aware(row["expires_at"]) < _now():
            return "expired"
        if row["attempts"] >= 5:
            return "locked"
        if row["code_hash"] != _hash(f"{email}:{code.strip()}"):
            c.execute(email_codes.update().where(email_codes.c.id == row["id"]).values(attempts=row["attempts"] + 1))
            return "locked" if row["attempts"] + 1 >= 5 else "wrong"
        c.execute(delete(email_codes).where(email_codes.c.email == email))
    return "ok"
