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
from typing import List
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
from . import auth  # noqa: E402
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
    branch: str = Field("", max_length=120)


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
            "database": db.kind() if DB_OK else None, "auto_reviews": google_reviews.enabled(), "foodics": foodics.enabled(),
            "google_sign_in": auth.enabled()}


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


async def _analyze_many(texts, workspace_key=None, label="", owner="", dates=None, branch="", replied=None):
    dates = list(dates) if dates else [None] * len(texts)
    replied = list(replied) if replied else [None] * len(texts)
    triples = [(str(t).strip(), d, rp) for t, d, rp in zip(texts, dates, replied) if str(t).strip() and str(t).lower() != "nan"][:MAX_BATCH]
    pairs = [(t, d) for t, d, _ in triples]
    texts = [t for t, _ in pairs]
    if not texts:
        raise HTTPException(400, "No reviews found. Make sure your file has a column called 'text' or 'review'.")
    ws = _workspace_or_none(workspace_key)
    probs = MODEL.predict(texts)
    topics = await ai.topics_for(texts)
    rows = [_result(t, p, tp) for t, p, tp in zip(texts, probs, topics)]
    for r, (_, d, rp) in zip(rows, triples):
        if d:
            r["date"] = str(d)[:10]
        if rp is not None:
            r["replied"] = bool(rp)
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
    return await _analyze_many(body.texts, x_workspace_key, body.label or "Pasted reviews", body.owner, branch=body.branch)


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
async def analyze_csv(file: UploadFile = File(...), owner: str = Form(default=""), branch: str = Form(default=""),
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
                               dates=[_parse_day(d) for _, d in texts], branch=branch)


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
def rename_workspace(body: WorkspaceIn, x_workspace_key: Optional[str] = Header(default=None),
                     authorization: Optional[str] = Header(default=None)):
    ws = _need_ws(x_workspace_key)
    if db.member_count(ws["id"]):
        user = _need_user(authorization)
        if db.role_of(ws["id"], user["id"]) != "owner":
            raise HTTPException(403, "Only the company owner can change the company name.")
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
                                dates=[_parse_day(r["date"]) for r in got["reviews"]], branch=body.branch,
                                replied=[r.get("replied") for r in got["reviews"]])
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
async def find_places(q: str, category: str = "", mode: str = "name"):
    """Real business details (address, phone, hours, map) from OpenStreetMap.

    mode=name: a business name, best match first. mode=area: places in an area (e.g. JLT), optionally one type.
    """
    if len(q.strip()) < 2:
        raise HTTPException(400, "Type at least 2 letters.")
    try:
        if mode == "area":
            got = await places.in_area(q, category)
            return {"query": q.strip(), "mode": "area", "area": got["area"], "places": got["places"],
                    "attribution": places.ATTRIBUTION, "categories": {k: v["label"] for k, v in places.CATEGORIES.items()}}
        results = await places.search(q, category=category)
    except Exception as e:
        print("Place search failed:", e)
        raise HTTPException(502, "Couldn't reach OpenStreetMap just now. Try again in a minute.")
    return {"query": q.strip(), "mode": "name", "places": results, "attribution": places.ATTRIBUTION,
            "categories": {k: v["label"] for k, v in places.CATEGORIES.items()}}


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
    money = {"amount", "total", "last_12_months", "avg_week", "last_4_weeks", "expected", "low", "high",
             "last_week_total", "last_year_total", "avg_ticket", "avg_ticket_last_week", "year_to_date", "next_week_estimate"}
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
        rnd = __import__("random").Random(branch)
        result_rows = [{**_result(t, p, topic), "date": d.isoformat(),
                        "replied": rnd.random() < (0.45 if _result(t, p, topic)["sentiment"] == "negative" else 0.7)}
                       for (t, d, topic), p in zip(items, probs)]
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


# ---------- Accounts: Google sign-in, company profile, staff ----------

def _bearer(authorization: Optional[str]) -> str:
    a = (authorization or "").strip()
    return a[7:].strip() if a.lower().startswith("bearer ") else a


def _need_user(authorization: Optional[str]):
    _need_db()
    user = db.session_user(_bearer(authorization))
    if not user:
        raise HTTPException(401, "Please sign in again.")
    return user


def _me_payload(user, ws_id=None):
    companies = db.memberships(user["id"])
    current = next((c for c in companies if c["workspace_id"] == ws_id), companies[0] if companies else None)
    ws = db.get_workspace_by_id(current["workspace_id"]) if current else None
    return {"user": user, "companies": [{"name": c["name"] or "Unnamed company", "role": c["role"], "key": c["key"]} for c in companies],
            "workspace_key": current["key"] if current else None, "role": current["role"] if current else None,
            "company": db.company(ws) if ws else None}


class GoogleIn(BaseModel):
    credential: str


@app.post("/auth/google")
async def auth_google(body: GoogleIn, x_workspace_key: Optional[str] = Header(default=None)):
    """Sign in. First time: join a company that invited you, or keep this browser's trial data, or start a new company."""
    _need_db()
    try:
        info = await auth.verify_google(body.credential)
    except auth.AuthError as e:
        raise HTTPException(401, str(e))
    user = db.upsert_user(info["sub"], info["email"], info["name"], info["picture"])
    joined = None
    for ws_id in db.take_invites(user["email"]):
        db.add_member(ws_id, user["id"], "staff")
        joined = joined or ws_id
    if not db.memberships(user["id"]):
        trial = db.get_workspace(x_workspace_key or "") if x_workspace_key else None
        if trial and db.member_count(trial["id"]) == 0:
            db.add_member(trial["id"], user["id"], "owner")          # keep what they tried before signing in
            joined = trial["id"]
        else:
            ws = db.create_workspace("")
            new = db.get_workspace(ws["key"])
            db.add_member(new["id"], user["id"], "owner")
            joined = new["id"]
    token = db.new_session(user["id"])
    return {"session": token, **_me_payload(user, joined)}


@app.get("/auth/me")
def auth_me(authorization: Optional[str] = Header(default=None), x_workspace_key: Optional[str] = Header(default=None)):
    user = _need_user(authorization)
    ws = db.get_workspace(x_workspace_key or "") if x_workspace_key else None
    return _me_payload(user, ws["id"] if ws else None)


@app.post("/company/new")
def company_new(authorization: Optional[str] = Header(default=None)):
    """Start a new company (e.g. after being removed from one, or to manage a second business)."""
    user = _need_user(authorization)
    ws = db.create_workspace("")
    new = db.get_workspace(ws["key"])
    db.add_member(new["id"], user["id"], "owner")
    return _me_payload(user, new["id"])


@app.post("/auth/logout")
def auth_logout(authorization: Optional[str] = Header(default=None)):
    if DB_OK:
        db.end_session(_bearer(authorization))
    return {"ok": True}


class CompanyIn(BaseModel):
    name: Optional[str] = Field(None, max_length=120)
    business_type: Optional[str] = Field(None, max_length=40)
    currency: Optional[str] = Field(None, max_length=3)
    branches: Optional[List[dict]] = None
    review_sources: Optional[List[str]] = None
    setup_done: Optional[bool] = None


BUSINESS_TYPES = {"restaurant", "retail", "clothing", "hotel", "services", "private"}


@app.get("/company")
def get_company(x_workspace_key: Optional[str] = Header(default=None)):
    ws = _need_ws(x_workspace_key)
    return {**db.company(ws), "members": db.member_count(ws["id"])}


@app.patch("/company")
def patch_company(body: CompanyIn, x_workspace_key: Optional[str] = Header(default=None),
                  authorization: Optional[str] = Header(default=None)):
    ws = _need_ws(x_workspace_key)
    if db.member_count(ws["id"]):                                    # a signed-up company: only its owner changes the profile
        user = _need_user(authorization)
        if db.role_of(ws["id"], user["id"]) != "owner":
            raise HTTPException(403, "Only the company owner can change these settings.")
    fields = {k: v for k, v in body.dict().items() if v is not None}
    if "business_type" in fields and fields["business_type"] not in BUSINESS_TYPES:
        raise HTTPException(400, "Unknown business type.")
    if "currency" in fields and fields["currency"].upper() not in ("AED", "USD", "INR"):
        raise HTTPException(400, "Choose AED, USD or INR.")
    db.update_company(ws["id"], **fields)
    return db.company(db.get_workspace_by_id(ws["id"]))


def _need_owner(x_workspace_key, authorization):
    ws = _need_ws(x_workspace_key)
    user = _need_user(authorization)
    role = db.role_of(ws["id"], user["id"])
    if not role:
        raise HTTPException(403, "You're not part of this company.")
    return ws, user, role


@app.get("/company/people")
def company_people(x_workspace_key: Optional[str] = Header(default=None), authorization: Optional[str] = Header(default=None)):
    ws, user, role = _need_owner(x_workspace_key, authorization)
    return {**db.list_members(ws["id"]), "you": user["id"], "your_role": role}


class InviteIn(BaseModel):
    email: str = Field(..., min_length=3, max_length=200)


@app.post("/company/invites")
def company_invite(body: InviteIn, x_workspace_key: Optional[str] = Header(default=None),
                   authorization: Optional[str] = Header(default=None)):
    ws, user, role = _need_owner(x_workspace_key, authorization)
    if role != "owner":
        raise HTTPException(403, "Only the owner can invite people.")
    email = body.email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(400, "That doesn't look like an email address.")
    db.add_invite(ws["id"], email)
    return db.list_members(ws["id"])


@app.delete("/company/invites/{invite_id}")
def company_uninvite(invite_id: int, x_workspace_key: Optional[str] = Header(default=None),
                     authorization: Optional[str] = Header(default=None)):
    ws, user, role = _need_owner(x_workspace_key, authorization)
    if role != "owner":
        raise HTTPException(403, "Only the owner can do that.")
    db.remove_invite(ws["id"], invite_id)
    return db.list_members(ws["id"])


@app.delete("/company/members/{user_id}")
def company_remove(user_id: int, x_workspace_key: Optional[str] = Header(default=None),
                   authorization: Optional[str] = Header(default=None)):
    ws, user, role = _need_owner(x_workspace_key, authorization)
    if role != "owner":
        raise HTTPException(403, "Only the owner can remove people.")
    if user_id == user["id"]:
        raise HTTPException(400, "You can't remove yourself.")
    db.remove_member(ws["id"], user_id)
    new_key = db.rotate_key(ws["id"])          # the removed person's copy of the code stops working
    return {**db.list_members(ws["id"]), "workspace_key": new_key}


@app.get("/my-reviews")
def get_my_reviews(x_workspace_key: Optional[str] = Header(default=None)):
    """All of my company's own reviews from every source, with replied / not replied."""
    ws = _need_ws(x_workspace_key)
    rows = db.my_reviews(ws["id"], ws.get("business", ""))
    if not rows:
        return {"total": 0, "rows": []}
    out = _summarise(rows)
    out["replied_counts"] = {"replied": sum(r["replied"] is True for r in rows),
                             "not_replied": sum(r["replied"] is False for r in rows),
                             "unknown": sum(r["replied"] is None for r in rows)}
    out["branches"] = sorted({r["branch"] for r in rows if r["branch"]})
    return out


class RepliedIn(BaseModel):
    replied: bool = True


@app.post("/my-reviews/{review_id}/replied")
def mark_replied(review_id: int, body: RepliedIn, x_workspace_key: Optional[str] = Header(default=None)):
    ws = _need_ws(x_workspace_key)
    if not db.set_replied(ws["id"], review_id, body.replied):
        raise HTTPException(404, "That review wasn't found.")
    return {"ok": True}


# ---------- Weekly report (sales) and questions about sales ----------

@app.get("/sales/weekly")
def sales_weekly(currency: str = "AED", week: str = "", x_workspace_key: Optional[str] = Header(default=None)):
    ws = _need_ws(x_workspace_key)
    rows = db.sales_rows(ws["id"])
    rep = sales.weekly_report(rows, _parse_day(week) if week else None)
    if rep.get("has_sales"):
        dash = sales.dashboard(rows, [])
        if dash.get("forecast", {}).get("available") and dash["forecast"].get("weekly"):
            rep["next_week_estimate"] = dash["forecast"]["weekly"][0]["amount"]
    r = fx.rates()
    rate = r["rates"].get(currency.upper(), 1.0)
    rep = _convert(rep, rate)
    rep.update(currency=currency.upper() if currency.upper() in r["rates"] else "AED", business=ws.get("business", ""),
               sample=bool(rows) and all(x["source"] == "sample" for x in rows))
    return rep


class WeeklyAIIn(BaseModel):
    currency: str = "AED"
    week: str = ""


@app.post("/ai/weekly-sales")
async def ai_weekly_sales(body: WeeklyAIIn, x_workspace_key: Optional[str] = Header(default=None)):
    if not ai.ai_enabled():
        raise HTTPException(503, "The AI summary needs LLM_API_KEY in the backend settings.")
    rep = sales_weekly(body.currency, body.week, x_workspace_key)
    if not rep.get("has_sales"):
        raise HTTPException(400, "Add sales first.")
    rep = {k: v for k, v in rep.items() if k not in ("weeks",)}
    try:
        return {"text": await ai.weekly_sales_summary(rep, rep.get("business", ""), rep["currency"])}
    except RuntimeError as e:
        raise HTTPException(503, str(e))


class AskIn(BaseModel):
    question: str = Field(..., min_length=3, max_length=400)
    currency: str = "AED"


def _monthly(rows):
    m = {}
    for r in rows:
        k = r["day"].strftime("%Y-%m")
        m[k] = m.get(k, 0) + r["amount"]
    return [{"month": k, "amount": round(v, 2)} for k, v in sorted(m.items())][-18:]


@app.post("/ai/sales-ask")
async def ai_sales_ask(body: AskIn, x_workspace_key: Optional[str] = Header(default=None)):
    if not ai.ai_enabled():
        raise HTTPException(503, "Questions need LLM_API_KEY in the backend settings.")
    ws = _need_ws(x_workspace_key)
    rows = db.sales_rows(ws["id"])
    if not rows:
        raise HTTPException(400, "Add sales first, then ask about them.")
    rate = fx.rates()["rates"].get(body.currency.upper(), 1.0)
    dash = sales.dashboard(rows, db.my_dated_reviews(ws["id"], ws.get("business", "")))
    fc = {k: v for k, v in (dash.get("forecast") or {}).items() if k != "weekly"}
    by_channel, by_branch = {}, {}
    for r in rows:
        if r["day"] > rows[-1]["day"] - timedelta(days=365):
            by_channel[r["channel"] or "all"] = by_channel.get(r["channel"] or "all", 0) + r["amount"]
            by_branch[r["branch"] or "all"] = by_branch.get(r["branch"] or "all", 0) + r["amount"]
    facts = _convert({"kpis": dash["kpis"], "forecast": fc, "branches": dash["branch_table"],
                      "last_12_months_by_channel": [{"name": k, "amount": round(v, 2)} for k, v in by_channel.items()],
                      "last_12_months_by_branch": [{"name": k, "amount": round(v, 2)} for k, v in by_branch.items()],
                      "monthly": [{"month": m["month"], "amount": m["amount"]} for m in _monthly(rows)],
                      "insights": [i["text"] for i in dash["insights"]]}, rate)
    try:
        return {"text": await ai.answer_sales_question(body.question.strip(), facts, ws.get("business", ""), body.currency.upper())}
    except RuntimeError as e:
        raise HTTPException(503, str(e))
