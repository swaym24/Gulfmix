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
import secrets
from datetime import datetime, timezone

from sqlalchemy import (Column, Date, DateTime, Float, ForeignKey, Integer, MetaData, String, Table, Text, UniqueConstraint,
                        create_engine, delete, func, insert, select)

meta = MetaData()

workspaces = Table(
    "workspaces", meta,
    Column("id", Integer, primary_key=True),
    Column("key", String(64), unique=True, nullable=False, index=True),
    Column("business", String(120), nullable=False, default=""),
    Column("created_at", DateTime(timezone=True), nullable=False),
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
                       connect_args={"check_same_thread": False} if IS_SQLITE else {})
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
    if "review_date" not in rcols:
        with engine.begin() as c:
            c.execute(text("ALTER TABLE reviews ADD COLUMN review_date DATE"))


def kind():
    return "sqlite" if IS_SQLITE else "postgres"


def _now():
    return datetime.now(timezone.utc)


def create_workspace(business: str = "") -> dict:
    key = secrets.token_urlsafe(24)
    with engine.begin() as c:
        c.execute(insert(workspaces).values(key=key, business=business[:120], created_at=_now()))
    return {"key": key, "business": business}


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
             "style": r["style"], "topic": r["topic"], "review_date": _as_date(r.get("date"))} for r in batch["rows"]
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
    with engine.begin() as c:
        for r in rows:
            c.execute(delete(sales).where(sales.c.workspace_id == ws_id, sales.c.day == r["day"],
                                          sales.c.branch == r["branch"], sales.c.channel == r["channel"]))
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
        return c.execute(delete(sales).where(sales.c.workspace_id == ws_id)).rowcount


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
