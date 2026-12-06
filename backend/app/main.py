"""GulfMix Sentiment API.

Run locally:   uvicorn app.main:app --reload --port 8000
Docs:          http://localhost:8000/docs
"""
from typing import Optional
import csv
import io
import json
import os
from datetime import date, datetime, timedelta, timezone
from collections import Counter

from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import RedirectResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

load_dotenv()

from . import ai  # noqa: E402  (needs env loaded first)
from . import db  # noqa: E402
from . import model as model_mod  # noqa: E402
from . import places  # noqa: E402
from . import google_reviews  # noqa: E402
from . import fx, foodics, sales, sample_data  # noqa: E402
from .text_utils import detect_style, tokens_with_script  # noqa: E402

app = FastAPI(title="GulfMix Sentiment API", version="1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in os.getenv("FRONTEND_ORIGIN", "*").split(",")],
    allow_methods=["*"], allow_headers=["*"],
)

MODEL, DEMO = model_mod.load_model()
try:
    db.init()
    DB_OK = True
except Exception as e:  # the app still analyses reviews without a database
    print("Database not available:", e)
    DB_OK = False
LABELS = model_mod.LABELS
MAX_BATCH = int(os.getenv("MAX_BATCH", "2000"))


class ReviewIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)


class BatchIn(BaseModel):
    texts: list[str]
    label: str = ""
    owner: str = ""        # "" = my business, otherwise the competitor's name


class WorkspaceIn(BaseModel):
    business: str = ""


class TopicsIn(BaseModel):
    texts: list[str]


class ReplyIn(BaseModel):
    text: str
    sentiment: str = "unknown"
    business: str = ""
    tone: str = "warm and professional"


class SummaryIn(BaseModel):
    reviews: list[dict]
    business: str = ""


def _result(text, probs, topic):
    best = max(range(3), key=lambda i: probs[i])
    return {"text": text, "sentiment": LABELS[best], "confidence": round(probs[best], 3),
            "scores": {l: round(p, 3) for l, p in zip(LABELS, probs)},
            "style": detect_style(text), "topic": topic}


@app.get("/health")
def health():
    return {"status": "ok", "model": MODEL.name, "demo_mode": DEMO, "ai_enabled": ai.ai_enabled(),
            "database": db.kind() if DB_OK else None, "auto_reviews": google_reviews.enabled(), "foodics": foodics.enabled()}


@app.post("/analyze")
async def analyze(body: ReviewIn):
    text = body.text.strip()
    probs = MODEL.predict([text])[0]
    topic = (await ai.topics_for([text]))[0]
    return {**_result(text, probs, topic), "tokens": tokens_with_script(text), "demo_mode": DEMO}


def _summarise(rows):
    by_topic = {}
    for r in rows:
        d = by_topic.setdefault(r["topic"], {"topic": r["topic"], "negative": 0, "neutral": 0, "positive": 0})
        d[r["sentiment"]] += 1
    counts = Counter(r["sentiment"] for r in rows)
    worst = sorted([r for r in rows if r["sentiment"] == "negative"], key=lambda r: -r["confidence"])[:8]
    return {
        "total": len(rows),
        "sentiment_counts": {l: counts.get(l, 0) for l in LABELS},
        "style_counts": dict(Counter(r["style"] for r in rows)),
        "by_topic": sorted(by_topic.values(), key=lambda d: -(d["negative"] + d["neutral"] + d["positive"])),
        "worst": worst,
        "rows": rows,
        "demo_mode": DEMO,
    }


def _workspace_or_none(key):
    if not key or not DB_OK:
        return None
    ws = db.get_workspace(key)
    if not ws:
        raise HTTPException(404, "That workspace code wasn't found. Check it, or start a new workspace.")
    return ws


async def _analyze_many(texts, workspace_key=None, label="", owner="", dates=None, branch=""):
    dates = list(dates) if dates else [None] * len(texts)
    pairs = [(str(t).strip(), d) for t, d in zip(texts, dates) if str(t).strip() and str(t).lower() != "nan"][:MAX_BATCH]
    texts = [t for t, _ in pairs]
    if not texts:
        raise HTTPException(400, "No reviews found. Make sure your file has a column called 'text' or 'review'.")
    ws = _workspace_or_none(workspace_key)
    probs = MODEL.predict(texts)
    topics = await ai.topics_for(texts)
    rows = [_result(t, p, tp) for t, p, tp in zip(texts, probs, topics)]
    for r, (_, d) in zip(rows, pairs):
        if d:
            r["date"] = str(d)[:10]
    batch = _summarise(rows)
    batch["owner"] = owner.strip()
    batch["branch"] = branch.strip()
    if ws:
        try:
            batch["upload_id"] = db.save_upload(ws["id"], label, batch, owner, branch)
        except Exception as e:
            print("Save failed:", e)
            batch["save_error"] = "Your results are shown but couldn't be saved to history. Try again later."
    return batch


@app.post("/analyze-batch")
async def analyze_batch(body: BatchIn, x_workspace_key: Optional[str] = Header(default=None)):
    return await _analyze_many(body.texts, x_workspace_key, body.label or "Pasted reviews", body.owner)


TEXT_KEYS = ("comment", "text", "review", "reviewtext", "review_text", "body", "content")
DATE_KEYS = ("date", "review_date", "reviewdate", "createtime", "create_time", "created", "created_at", "time", "updatetime")


def _clean_google(text: str) -> str:
    """Google adds '(Translated by Google) ... (Original) ...' - keep the customer's original words."""
    if "(Original)" in text:
        return text.split("(Original)", 1)[1].strip()
    return text.replace("(Translated by Google)", "").strip()


def _texts_from_json(data) -> list:
    """Finds (review text, date) pairs in any JSON shape, e.g. Google Takeout's reviews.json."""
    found = []

    def walk(node):
        if isinstance(node, dict):
            date = next((v for k, v in node.items() if isinstance(v, str) and k.lower() in DATE_KEYS), None)
            for k, v in node.items():
                if isinstance(v, str) and k.lower() in TEXT_KEYS and v.strip():
                    found.append((_clean_google(v), date))
                elif not (isinstance(v, str) and k.lower() in DATE_KEYS):
                    walk(v)
        elif isinstance(node, list):
            for v in node:
                if isinstance(v, str) and v.strip():
                    found.append((v, None))
                else:
                    walk(v)
    walk(data)
    return found


def _texts_from_csv(raw: str) -> list:
    """Returns (review text, date or None) pairs."""
    names = ("text", "review", "reviews", "comment", "comments")
    rows = [r for r in csv.reader(io.StringIO(raw)) if any(c.strip() for c in r)]
    if not rows:
        raise HTTPException(400, "That file is empty.")
    header = [h.strip().lower() for h in rows[0]]
    col = next((i for i, h in enumerate(header) if h in names), None)
    dcol = next((i for i, h in enumerate(header) if h.replace(" ", "_") in DATE_KEYS), None)
    if col is not None and all(len(r) == len(header) for r in rows[1:]):
        return [(r[col], r[dcol] if dcol is not None else None) for r in rows[1:] if len(r) > col]
    if len(header) == 1 or col is not None:
        # single-column file with unquoted commas: treat every line as one review
        lines = [l.strip() for l in raw.splitlines() if l.strip()]
        lines = lines[1:] if lines and lines[0].strip().lower() in names else lines
        return [(l, None) for l in lines]
    raise HTTPException(400, f"No 'text' or 'review' column found. Columns in your file: {rows[0]}. "
                             "Rename the column with the reviews to 'review'.")


@app.post("/analyze-csv")
async def analyze_csv(file: UploadFile = File(...), owner: str = Form(default=""),
                      x_workspace_key: Optional[str] = Header(default=None)):
    """Accepts .csv (a 'review' or 'text' column), .txt (one review per line) or .json (e.g. Google Takeout)."""
    raw = (await file.read()).decode("utf-8-sig", errors="ignore")
    name = (file.filename or "").lower()
    if name.endswith((".xlsx", ".xls")):
        raise HTTPException(400, "Excel files aren't supported yet. In Excel choose File > Save As > CSV, then upload that.")
    if name.endswith(".json") or raw.lstrip().startswith(("{", "[")):
        try:
            texts = _texts_from_json(json.loads(raw))
        except json.JSONDecodeError:
            raise HTTPException(400, "That JSON file couldn't be read. Is it the reviews.json from Google Takeout?")
        if not texts:
            raise HTTPException(400, "No review text found in that JSON file. Reviews with only a star rating have no text.")
    elif name.endswith(".txt"):
        texts = [(l.strip(), None) for l in raw.splitlines() if l.strip()]
    else:
        texts = _texts_from_csv(raw)
    return await _analyze_many([t for t, _ in texts], x_workspace_key, file.filename or "Uploaded file", owner,
                               dates=[_parse_day(d) for _, d in texts])


def _parse_day(value):
    """Turns common date formats (2026-12-01, 01/12/2026, 2026-12-01T10:00:00Z, 1 Dec 2026) into a date, or None."""
    from datetime import datetime as _dt
    if not value:
        return None
    v = str(value).strip()
    try:
        return _dt.fromisoformat(v.replace("Z", "+00:00")).date()
    except ValueError:
        pass
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d", "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y"):
        try:
            return _dt.strptime(v.split("T")[0].split(" ")[0] if fmt.count(" ") == 0 else v, fmt).date()
        except ValueError:
            continue
    return None


# ---------- Workspaces and history (saved in the database) ----------

def _need_db():
    if not DB_OK:
        raise HTTPException(503, "History isn't available: the database isn't connected. Set DATABASE_URL.")


def _need_ws(key):
    _need_db()
    ws = db.get_workspace(key or "")
    if not ws:
        raise HTTPException(404, "That workspace code wasn't found. Check it, or start a new workspace.")
    return ws


@app.post("/workspaces")
def create_workspace(body: WorkspaceIn):
    _need_db()
    return db.create_workspace(body.business.strip())


@app.get("/workspace")
def get_workspace(x_workspace_key: Optional[str] = Header(default=None)):
    ws = _need_ws(x_workspace_key)
    return {"business": ws["business"], "created_at": ws["created_at"].isoformat()}


@app.patch("/workspace")
def rename_workspace(body: WorkspaceIn, x_workspace_key: Optional[str] = Header(default=None)):
    ws = _need_ws(x_workspace_key)
    db.rename_workspace(ws["id"], body.business.strip())
    return {"business": body.business.strip()}


@app.get("/history")
def history(x_workspace_key: Optional[str] = Header(default=None)):
    ws = _need_ws(x_workspace_key)
    return {"business": ws.get("business", ""), "uploads": db.list_uploads(ws["id"]), "topics": db.topic_trend(ws["id"], ws.get("business", "")),
            "compare": db.compare(ws["id"]), "searches": db.list_searches(ws["id"])}


class FetchIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    address: str = Field("", max_length=300)
    mine: bool = False          # True when these are my own business's reviews
    branch: str = Field("", max_length=120)


@app.post("/reviews/fetch-and-analyze")
async def fetch_and_analyze(body: FetchIn, x_workspace_key: Optional[str] = Header(default=None)):
    """Get the business's latest Google reviews and analyse them in one step, no copy and paste."""
    try:
        got = await google_reviews.fetch(body.name.strip(), body.address.strip())
    except google_reviews.ReviewsError as e:
        raise HTTPException(503, str(e))
    except Exception as e:
        print("Review fetch failed:", e)
        raise HTTPException(502, "Couldn't fetch reviews just now. Try again in a minute, or paste them instead.")
    if not got["reviews"]:
        raise HTTPException(404, f"{got['place']['name']} has no written Google reviews to analyse yet.")
    owner = "" if body.mine else body.name.strip()
    label = f"{body.name.strip()}{' ' + body.branch.strip() if body.branch.strip() else ''} (Google reviews)"
    ws = _workspace_or_none(x_workspace_key)
    if ws:
        try:
            db.delete_uploads_with_label(ws["id"], label)     # keep only the newest fetch per business
        except Exception as e:
            print("Couldn't remove the older fetch:", e)
    batch = await _analyze_many([r["text"] for r in got["reviews"]], x_workspace_key, label, owner,
                                dates=[_parse_day(r["date"]) for r in got["reviews"]], branch=body.branch)
    batch["place"] = got["place"]
    return batch


class SearchIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    address: str = Field("", max_length=300)


@app.post("/searches")
def add_search(body: SearchIn, x_workspace_key: Optional[str] = Header(default=None)):
    ws = _need_ws(x_workspace_key)
    return db.save_search(ws["id"], body.name, body.address)


@app.delete("/searches/{search_id}")
def remove_search(search_id: int, x_workspace_key: Optional[str] = Header(default=None)):
    ws = _need_ws(x_workspace_key)
    if not db.delete_search(ws["id"], search_id):
        raise HTTPException(404, "Not found.")
    return {"deleted": search_id}


@app.get("/history/search")
def history_search(q: str = "", owner: Optional[str] = None, sentiment: Optional[str] = None,
                   x_workspace_key: Optional[str] = Header(default=None)):
    ws = _need_ws(x_workspace_key)
    return {"results": db.search_reviews(ws["id"], q[:100], owner, sentiment)}


@app.get("/history/{upload_id}")
def history_item(upload_id: int, x_workspace_key: Optional[str] = Header(default=None)):
    ws = _need_ws(x_workspace_key)
    up, rows = db.get_upload_rows(ws["id"], upload_id)
    if not up:
        raise HTTPException(404, "That saved upload wasn't found.")
    rows = [{"text": r["text"], "sentiment": r["sentiment"], "confidence": r["confidence"], "style": r["style"],
             "topic": r["topic"], **({"date": r["review_date"].isoformat()} if r.get("review_date") else {})} for r in rows]
    return {**_summarise(rows), "upload_id": upload_id, "label": up["label"], "owner": up["owner"], "created_at": up["created_at"]}


@app.delete("/history/{upload_id}")
def history_delete(upload_id: int, x_workspace_key: Optional[str] = Header(default=None)):
    ws = _need_ws(x_workspace_key)
    if not db.delete_upload(ws["id"], upload_id):
        raise HTTPException(404, "That saved upload wasn't found.")
    return {"deleted": upload_id}


class TranslateIn(BaseModel):
    texts: list[str]
    language: str = "English"


@app.get("/places")
async def find_places(q: str):
    """Real business details (address, phone, hours, map) from OpenStreetMap."""
    if len(q.strip()) < 2:
        raise HTTPException(400, "Type at least 2 letters of the business name.")
    try:
        results = await places.search(q)
    except Exception:
        raise HTTPException(502, "Couldn't reach OpenStreetMap just now. Try again in a minute.")
    return {"query": q.strip(), "places": results, "attribution": places.ATTRIBUTION}


@app.get("/ai/languages")
def ai_languages():
    return {"languages": ai.LANGUAGES}


@app.post("/ai/translate")
async def ai_translate(body: TranslateIn):
    try:
        return {"translations": await ai.translate_many(body.texts[:50], body.language)}
    except RuntimeError as e:
        raise HTTPException(503, str(e))


@app.post("/ai/topics")
async def ai_topics(body: TopicsIn):
    texts = [str(t) for t in body.texts][:MAX_BATCH]
    return {"topics": await ai.topics_for(texts), "ai": ai.ai_enabled()}


@app.post("/ai/reply")
async def ai_reply(body: ReplyIn):
    try:
        return {"reply": await ai.suggest_reply(body.text, body.sentiment, body.business, body.tone)}
    except RuntimeError as e:
        raise HTTPException(503, str(e))


@app.post("/ai/summary")
async def ai_summary(body: SummaryIn):
    if not body.reviews:
        raise HTTPException(400, "Analyse some reviews first, then ask for the report.")
    try:
        return {"summary": await ai.weekly_summary(body.reviews, body.business)}
    except RuntimeError as e:
        raise HTTPException(503, str(e))


# ---------- Sales next to reviews ----------

def _convert(obj, rate):
    """Converts every money field in the dashboard from AED to the chosen currency."""
    money = {"amount", "total", "last_12_months", "avg_week", "last_4_weeks", "expected", "low", "high"}
    if isinstance(obj, dict):
        return {k: (round(v * rate, 2) if k in money and isinstance(v, (int, float)) else _convert(v, rate)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_convert(v, rate) for v in obj]
    return obj


@app.get("/fx")
def get_fx():
    return fx.rates()


@app.post("/sales/upload")
async def sales_upload(file: UploadFile = File(...), currency: str = Form(default="AED"),
                       x_workspace_key: Optional[str] = Header(default=None)):
    """A CSV of daily sales or of single orders (date, sales; optional branch, orders, channel)."""
    ws = _need_ws(x_workspace_key)
    name = (file.filename or "").lower()
    if name.endswith((".xlsx", ".xls")):
        raise HTTPException(400, "Save the sheet as CSV first: in Excel, File > Save As > CSV UTF-8.")
    raw = (await file.read()).decode("utf-8-sig", errors="ignore")
    try:
        parsed = sales.parse_sales_csv(raw, _parse_day)
        rate = fx.rates()["rates"].get(currency.upper())
        if not rate:
            raise ValueError("Choose AED, USD or INR for the file's currency.")
        rows = [{**r, "amount": r["amount"] / rate} for r in parsed["rows"]]
    except ValueError as e:
        raise HTTPException(400, str(e))
    db.upsert_sales(ws["id"], rows, "upload")
    days = sorted({r["day"] for r in rows})
    return {"saved": len(rows), "skipped": parsed["skipped"], "first_day": days[0].isoformat(), "last_day": days[-1].isoformat(),
            "branches": sorted({r["branch"] for r in rows if r["branch"]}), "columns": parsed["columns"]}


@app.get("/sales/dashboard")
async def sales_dashboard(currency: str = "AED", x_workspace_key: Optional[str] = Header(default=None)):
    ws = _need_ws(x_workspace_key)
    rows = db.sales_rows(ws["id"])
    conn = db.get_integration(ws["id"], "foodics")
    data = sales.dashboard(rows, db.my_dated_reviews(ws["id"], ws.get("business", "")))
    r = fx.rates()
    rate = r["rates"].get(currency.upper(), 1.0)
    data = _convert(data, rate)
    data.update(currency=currency.upper() if currency.upper() in r["rates"] else "AED", rate=rate,
                inr_live=r["inr_live"], business=ws.get("business", ""),
                sample=bool(rows) and all(x["source"] == "sample" for x in rows),
                foodics={"available": foodics.enabled(), "connected": bool(conn),
                         "last_sync": conn["last_sync"].isoformat() if conn and conn.get("last_sync") else None})
    return data


@app.delete("/sales")
def sales_clear(x_workspace_key: Optional[str] = Header(default=None)):
    ws = _need_ws(x_workspace_key)
    n = db.clear_sales(ws["id"])
    for u in db.list_uploads(ws["id"]):
        if u["label"].startswith("Sample reviews"):
            db.delete_upload(ws["id"], u["id"])
    return {"deleted": n}


@app.post("/sales/sample")
async def sales_sample(x_workspace_key: Optional[str] = Header(default=None)):
    """15 months of realistic sample sales and reviews for a two-branch Dubai café, to try the dashboard."""
    ws = _need_ws(x_workspace_key)
    rows, by_branch = sample_data.build()
    db.clear_sales(ws["id"])
    for u in db.list_uploads(ws["id"]):
        if u["label"].startswith("Sample reviews"):
            db.delete_upload(ws["id"], u["id"])
    db.upsert_sales(ws["id"], rows, "sample")
    for branch, items in by_branch.items():
        texts = [t for t, _, _ in items]
        probs = MODEL.predict(texts)
        result_rows = [{**_result(t, p, topic), "date": d.isoformat()} for (t, d, topic), p in zip(items, probs)]
        db.save_upload(ws["id"], f"Sample reviews ({branch})", _summarise(result_rows), "", branch)
    return {"ok": True, "days": len({r["day"] for r in rows}), "reviews": sum(len(v) for v in by_branch.values())}


class ExplainIn(BaseModel):
    currency: str = "AED"


@app.post("/ai/sales-explain")
async def sales_explain(body: ExplainIn, x_workspace_key: Optional[str] = Header(default=None)):
    if not ai.ai_enabled():
        raise HTTPException(503, "AI explanations need LLM_API_KEY in the backend settings.")
    data = await sales_dashboard(body.currency, x_workspace_key)
    facts = {k: data.get(k) for k in ("kpis", "forecast", "insights", "branch_table", "currency")}
    if facts.get("forecast"):
        facts["forecast"] = {k: v for k, v in facts["forecast"].items() if k != "weekly"}
    try:
        return {"text": await ai.explain_sales(facts, data.get("business", ""), data["currency"])}
    except RuntimeError as e:
        raise HTTPException(503, str(e))


# ---------- Foodics: sales sync by themselves ----------

@app.post("/integrations/foodics/connect")
def foodics_connect(x_workspace_key: Optional[str] = Header(default=None)):
    ws = _need_ws(x_workspace_key)
    if not foodics.enabled():
        raise HTTPException(503, "The Foodics connection isn't switched on yet. Upload a sales CSV instead.")
    import secrets
    state = secrets.token_urlsafe(24)
    db.start_integration(ws["id"], "foodics", state)
    return {"url": foodics.authorize_url(state)}


async def _foodics_sync(ws_id: int, days: int):
    conn = db.get_integration(ws_id, "foodics")
    if not conn:
        return
    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=days - 1)
    try:
        rows = await foodics.daily_sales(conn["access_token"], start, end)
        db.upsert_sales(ws_id, rows, "foodics")
        db.mark_synced(ws_id, "foodics")
    except Exception as e:
        print("Foodics sync failed:", e)


@app.get("/integrations/foodics/callback")
async def foodics_callback(background: BackgroundTasks, code: str = "", state: str = ""):
    site = os.getenv("FRONTEND_URL", "http://localhost:5173").rstrip("/")
    if not code or not state:
        return RedirectResponse(f"{site}/?tab=sales&foodics=cancelled")
    try:
        token = await foodics.exchange_code(code)
    except Exception as e:
        print("Foodics token exchange failed:", e)
        return RedirectResponse(f"{site}/?tab=sales&foodics=failed")
    ws_id = db.finish_integration("foodics", state, token)
    if not ws_id:
        return RedirectResponse(f"{site}/?tab=sales&foodics=failed")
    background.add_task(_foodics_sync, ws_id, 400)        # first sync: the last 13 months
    return RedirectResponse(f"{site}/?tab=sales&foodics=connected")


@app.post("/integrations/foodics/sync")
async def foodics_sync(background: BackgroundTasks, x_workspace_key: Optional[str] = Header(default=None)):
    ws = _need_ws(x_workspace_key)
    conn = db.get_integration(ws["id"], "foodics")
    if not conn:
        raise HTTPException(404, "Foodics isn't connected.")
    last = conn.get("last_sync")
    days = 400 if not last else max(3, (datetime.now(timezone.utc) - last.replace(tzinfo=last.tzinfo or timezone.utc)).days + 3)
    background.add_task(_foodics_sync, ws["id"], days)
    return {"started": True, "days": days}


@app.delete("/integrations/foodics")
def foodics_disconnect(x_workspace_key: Optional[str] = Header(default=None)):
    ws = _need_ws(x_workspace_key)
    db.remove_integration(ws["id"], "foodics")
    return {"disconnected": True}
