"""GulfMix Sentiment API.

Run locally:   uvicorn app.main:app --reload --port 8000
Docs:          http://localhost:8000/docs
"""
from typing import Optional
import asyncio
import csv
import re
import secrets
import io
import json
import os
from datetime import date, datetime, timedelta, timezone
from collections import Counter, defaultdict

import warnings
# NumPy on newer Apple-chip Macs (Accelerate) reports false "divide by zero / overflow / invalid value encountered in
# matmul" warnings even when the result is fine. Hide only those; any real NaN still shows up in the results checks.
warnings.filterwarnings("ignore", message=r".*encountered in matmul", category=RuntimeWarning)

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
from . import anomalies, bookings_io, complaint_cost, noshow, notify, sample_bookings  # noqa: E402
from . import auth, gloss, mailer  # noqa: E402
from .text_utils import detect_style, tokens_with_script  # noqa: E402

app = FastAPI(title="GulfMix Sentiment API", version="1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in os.getenv("FRONTEND_ORIGIN", "*").split(",")],
    allow_methods=["*"], allow_headers=["*"],
)

@app.middleware("http")
async def _errors_reach_the_website(request, call_next):
    """An unexpected error becomes a readable message. Without this the reply has no CORS header and the browser
    reports it as "can't reach the API", which hides the real problem."""
    try:
        return await call_next(request)
    except Exception as e:  # noqa: BLE001
        from fastapi.responses import JSONResponse
        print("Unexpected error on", request.url.path, "->", type(e).__name__, e)
        msg = str(e) if isinstance(e, RuntimeError) else f"Something went wrong on the server ({type(e).__name__}). Try again."
        origin = request.headers.get("origin")
        allowed = os.getenv("FRONTEND_ORIGIN", "*").strip() or "*"
        headers = {"Access-Control-Allow-Origin": origin if origin and (allowed == "*" or origin in allowed.split(",")) else allowed.split(",")[0]}
        return JSONResponse({"detail": msg}, status_code=500, headers=headers)


MODEL = model_mod.BackgroundModel()     # loads in the background: the API answers straight away
from . import topic_model as _tm  # noqa: E402
__import__("threading").Thread(target=_tm.get, daemon=True).start()   # topic model: loads in the background too
DB_OK, DB_ERROR, _db_tried = False, None, [0.0]


def _db_ready() -> bool:
    """Connect to the database, and if that failed (Wi-Fi blip, Neon waking up), try again at most every 15 seconds
    instead of staying offline until the server restarts. The app still analyses reviews without a database."""
    global DB_OK, DB_ERROR
    import time as _t
    if DB_OK or _t.time() - _db_tried[0] < 15:
        return DB_OK
    _db_tried[0] = _t.time()
    try:
        db.init()
        DB_OK, DB_ERROR = True, None
        print("Database connected:", db.kind())
    except Exception as e:
        DB_OK = False
        DB_ERROR = _db_reason(e)
        print("Database not available:", DB_ERROR, "| full error:", str(e).splitlines()[0][:300])
    return DB_OK


def _db_reason(e) -> str:
    """A plain reason for the website (never the connection string)."""
    m = str(e).lower()
    if "password authentication failed" in m:
        return "the database password in DATABASE_URL is wrong (it may have been reset in Neon): copy a fresh connection string from Neon > Connect"
    if ("could not translate host" in m or "name or service not known" in m or "nodename nor servname" in m
            or "failed to resolve host" in m or "name resolution" in m):
        return "the database address can't be found: check your internet connection and the host in DATABASE_URL"
    if "connection refused" in m:
        return "nothing answered at the database address: check DATABASE_URL (and, for a local database, that it's running)"
    if "timeout" in m or "timed out" in m:
        return "the database didn't answer in time: check your internet connection (Neon may be waking up; it retries by itself)"
    if "does not exist" in m:
        return "the database name in DATABASE_URL doesn't exist in Neon"
    if "ssl" in m:
        return "the secure connection to the database failed: keep ?sslmode=require at the end of DATABASE_URL"
    return "couldn't connect to the database (" + type(e).__name__ + "): see the backend terminal for details"


_db_ready()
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
    return {"text": text, "sentiment": model_mod.LABELS[best], "confidence": round(probs[best], 3),
            "scores": {l: round(p, 3) for l, p in zip(model_mod.LABELS, probs)},
            "style": detect_style(text), "topic": topic}


def _topic_info():
    from . import topic_model
    m = topic_model.get()
    return m.info if m else None


@app.get("/health")
def health():
    return {"status": "ok", "model": MODEL.name, "model_ready": MODEL.ready, "model_info": getattr(MODEL, "info", None), "demo_mode": MODEL.demo, "ai_enabled": ai.ai_enabled(),
            "database": db.kind() if _db_ready() else None, "database_error": None if DB_OK else DB_ERROR, "topic_model": _topic_info(), "auto_reviews": google_reviews.enabled(), "foodics": foodics.enabled(),
            "google_sign_in": auth.enabled(), "email_codes_sent": mailer.enabled()}


@app.post("/analyze")
async def analyze(body: ReviewIn):
    text = body.text.strip()
    probs = MODEL.predict([text])[0]
    topic = (await ai.topics_for([text]))[0]
    return {**_result(text, probs, topic), "tokens": tokens_with_script(text), "demo_mode": MODEL.demo}


def _summarise(rows):
    by_topic = {}
    for r in rows:
        d = by_topic.setdefault(r["topic"], {"topic": r["topic"], "negative": 0, "neutral": 0, "positive": 0})
        d[r["sentiment"]] += 1
    counts = Counter(r["sentiment"] for r in rows)
    worst = sorted([r for r in rows if r["sentiment"] == "negative"], key=lambda r: -r["confidence"])[:8]
    return {
        "total": len(rows),
        "sentiment_counts": {l: counts.get(l, 0) for l in model_mod.LABELS},
        "style_counts": dict(Counter(r["style"] for r in rows)),
        "by_topic": sorted(by_topic.values(), key=lambda d: -(d["negative"] + d["neutral"] + d["positive"])),
        "worst": worst,
        "rows": rows,
        "demo_mode": MODEL.demo,
    }


def _workspace_or_none(key):
    if not key or not _db_ready():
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
    if not _db_ready():
        raise HTTPException(503, f"The database isn't connected: {DB_ERROR or 'set DATABASE_URL'}.")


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
async def find_places(q: str, category: str = "", mode: str = "smart"):
    """Real business details (address, phone, hours, map) from OpenStreetMap.

    mode=name: a business name, best match first. mode=area: places in an area (e.g. JLT), optionally one type.
    """
    if len(q.strip()) < 2:
        raise HTTPException(400, "Type at least 2 letters.")
    try:
        if mode == "smart":
            got = await places.smart(q, category)
            return {**got, "mode": "smart", "attribution": places.ATTRIBUTION,
                    "categories": {k: v["label"] for k, v in places.CATEGORIES.items()}}
        if mode == "area":
            got = await places.in_area(q, category)
            return {"query": q.strip(), "mode": "area", "area": got["area"], "places": got["places"],
                    "attribution": places.ATTRIBUTION, "categories": {k: v["label"] for k, v in places.CATEGORIES.items()}}
        results = await places.search(q, category=category)
    except Exception as e:
        print("Place search failed:", e)
        raise HTTPException(502, "The free map servers are busy right now. Try again in a minute.")
    return {"query": q.strip(), "mode": "name", "places": results, "attribution": places.ATTRIBUTION,
            "categories": {k: v["label"] for k, v in places.CATEGORIES.items()}}


@app.get("/ai/languages")
def ai_languages():
    return {"languages": ai.LANGUAGES}


@app.post("/ai/translate")
async def ai_translate(body: TranslateIn):
    """A full translation from the AI. Without the AI (or if it fails), English gets a rough word-by-word meaning
    from GulfMix's own Gulf Arabizi and Arabic word list, so a manager can still see what the complaint was."""
    texts = body.texts[:50]
    problem = None
    if ai.ai_enabled():
        try:
            return {"translations": await ai.translate_many(texts, body.language), "rough": False}
        except Exception as e:
            problem = str(e) if isinstance(e, RuntimeError) else f"the AI failed ({type(e).__name__})"
            print("Translation failed:", problem)
    if body.language != "English":
        raise HTTPException(503, f"Couldn't translate into {body.language}: {problem}" if problem else
                            f"Translating into {body.language} needs the AI: add LLM_API_KEY to the backend settings.")
    return {"translations": [gloss.rough_english(t)["text"] for t in texts], "rough": True}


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
             "last_week_total", "last_year_total", "avg_ticket", "avg_ticket_last_week", "year_to_date", "next_week_estimate",
             "next_month", "next_3_months", "next_6_months", "cost_per_year", "expected_amount", "actual_amount", "annual_sales",
             "target", "so_far", "heading_for", "gap", "needed_per_day"}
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
    n_products = db.upsert_products(ws["id"], [{**p, "amount": p["amount"] / rate} for p in parsed.get("products", [])])
    days = sorted({r["day"] for r in rows})
    return {"saved": len(rows), "skipped": parsed["skipped"], "first_day": days[0].isoformat(), "last_day": days[-1].isoformat(),
            "branches": sorted({r["branch"] for r in rows if r["branch"]}), "columns": parsed["columns"],
            "products": len({p["product"] for p in parsed.get("products", [])}) if n_products else 0}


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
                sources=sorted({x["source"] for x in rows}),
                foodics={"available": foodics.enabled(), "connected": bool(conn),
                         "last_sync": conn["last_sync"].isoformat() if conn and conn.get("last_sync") else None})
    company = db.company(ws)
    data["targets"] = _convert({"rows": sales.target_progress(rows, company["targets"])}, rate)["rows"]
    data["products"] = _convert(sales.products_report(db.product_rows(ws["id"])), rate)
    return data


@app.delete("/sales")
def sales_clear(x_workspace_key: Optional[str] = Header(default=None)):
    ws = _need_ws(x_workspace_key)
    n = db.clear_sales(ws["id"])
    for u in db.list_uploads(ws["id"]):
        if u["label"].startswith("Sample reviews"):
            db.delete_upload(ws["id"], u["id"])
    return {"deleted": n}


_sample_reads: dict = {}          # the demo reuses the same review texts: read them once per server start
_last_demo_cleanup = [0.0]


@app.post("/demo")
async def start_demo():
    """A ready-made demo company (two-branch Dubai café and salon) with sample sales, reviews and appointments,
    so visitors can try every page without signing in. Each visitor gets their own copy."""
    _need_db()
    import time as _time
    if _time.time() - _last_demo_cleanup[0] > 3600:      # at most once an hour
        _last_demo_cleanup[0] = _time.time()
        try:
            db.delete_old_demos()
        except Exception as e:
            print("Demo cleanup failed:", e)
    ws = db.create_workspace("Demo: Karak & Co.")
    w = db.get_workspace(ws["key"])
    db.update_company(w["id"], name="Demo: Karak & Co.", business_type="restaurant", currency="AED", bookings=True,
                      branches=[{"name": "JLT", "area": "Cluster D, JLT"}, {"name": "Dubai Marina", "area": "Marina Walk"}],
                      review_sources=["google", "apps"], setup_done=True)
    await sales_sample(ws["key"])
    bookings_sample(ws["key"])
    return {"workspace_key": ws["key"], "company": db.company(db.get_workspace(ws["key"]))}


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
    db.upsert_products(ws["id"], sample_data.products(rows))
    last = max(r["day"] for r in rows)
    if not db.company(ws)["targets"]:                      # a target to show how tracking works: last year's month + 12%
        ly = sum(r["amount"] for r in rows if r["day"].year == last.year - 1 and r["day"].month == last.month)
        if ly:
            db.update_company(ws["id"], targets={last.strftime("%Y-%m"): round(ly * 1.12, -3)})
    # the sample reuses a few dozen review texts: read each distinct text once (fast even with the full model on CPU)
    unique = sorted({t for items in by_branch.values() for t, _, _ in items})
    todo = [t for t in unique if t not in _sample_reads]
    if todo:
        _sample_reads.update(zip(todo, MODEL.predict(todo)))
    read = {t: _sample_reads[t] for t in unique}
    for branch, items in by_branch.items():
        texts = [t for t, _, _ in items]
        probs = [read[t] for t in texts]
        rnd = __import__("random").Random(branch)
        result_rows = [{**_result(t, p, topic), "date": d.isoformat(),
                        "replied": rnd.random() < (0.45 if _result(t, p, topic)["sentiment"] == "negative" else 0.7)}
                       for (t, d, topic), p in zip(items, probs)]
        db.save_upload(ws["id"], f"Sample reviews ({branch})", _summarise(result_rows), "", branch)
    return {"ok": True, "days": len({r["day"] for r in rows}), "reviews": sum(len(v) for v in by_branch.values())}


_ml_cache: dict = {}


def _fingerprint(rows) -> str:
    """A short hash of the data itself, so two companies with identical data (every demo copy) share one result."""
    import hashlib
    h = hashlib.md5()
    for r in rows:
        h.update(repr(sorted((k, str(v)) for k, v in r.items() if k not in ("id", "workspace_id"))).encode())
    return h.hexdigest()


def _cached(kind, ws_id, rows, fn, extra=None):
    """Models are retrained only when the data changes. The key is the data's content, not the company, so every
    visitor's copy of the demo reuses one trained result instead of training the same models again."""
    key = (kind, _fingerprint(rows), _fingerprint(extra) if extra is not None else "")
    if key not in _ml_cache:
        if len(_ml_cache) > 200:
            _ml_cache.clear()
        _ml_cache[key] = fn()
    return _ml_cache[key]


@app.get("/sales/ml")
async def sales_ml(currency: str = "AED", x_workspace_key: Optional[str] = Header(default=None)):
    """The heavier machine-learning views: what complaints cost, and unusual days."""
    ws = _need_ws(x_workspace_key)
    rows = db.sales_rows(ws["id"])
    if not rows:
        return {"has_sales": False}
    reviews = db.my_dated_reviews(ws["id"], ws.get("business", ""))
    last = max(r["day"] for r in rows)
    annual = sum(r["amount"] for r in rows if (last - r["day"]).days < 365)
    def run():
        out = {"complaints": complaint_cost.estimate(rows, reviews, annual_sales=annual)}
        try:
            out["unusual"] = anomalies.find(rows, reviews)
        except Exception as e:                       # never break the page because one model failed
            print("Unusual-day model failed:", e)
            out["unusual"] = {"available": False, "reason": "The unusual-day model couldn't run on this data."}
        return out
    data = _cached("sales-ml", ws["id"], rows, run, extra=reviews)
    r = fx.rates()
    rate = r["rates"].get(currency.upper(), 1.0)
    return {**_convert(data, rate), "has_sales": True, "currency": currency.upper() if currency.upper() in r["rates"] else "AED"}


# ---------- Appointments ----------

@app.post("/bookings/upload")
async def bookings_upload(file: UploadFile = File(...), x_workspace_key: Optional[str] = Header(default=None)):
    """An appointments export from a booking app: one row per appointment with a date and a status."""
    ws = _need_ws(x_workspace_key)
    if (file.filename or "").lower().endswith((".xlsx", ".xls")):
        raise HTTPException(400, "Save the sheet as CSV first: in Excel, File > Save As > CSV UTF-8.")
    raw = (await file.read()).decode("utf-8-sig", errors="ignore")
    try:
        got = bookings_io.parse(raw, date.today())
    except ValueError as e:
        raise HTTPException(400, str(e))
    saved = db.upsert_bookings(ws["id"], got["rows"], "upload")
    days = sorted(r["start"].date() for r in got["rows"])
    return {**saved, "skipped": got["skipped"], "columns": got["columns"], "first_day": days[0].isoformat(),
            "last_day": days[-1].isoformat()}


class BookingDayIn(BaseModel):
    day: str
    branch: str = Field("", max_length=120)
    completed: int = Field(0, ge=0, le=2000)
    no_show: int = Field(0, ge=0, le=2000)
    cancelled: int = Field(0, ge=0, le=2000)


@app.post("/bookings/day")
def bookings_day(body: BookingDayIn, x_workspace_key: Optional[str] = Header(default=None)):
    ws = _need_ws(x_workspace_key)
    d = _parse_day(body.day)
    if not d:
        raise HTTPException(400, "Choose a date.")
    if d > date.today():
        raise HTTPException(400, "That day hasn't happened yet.")
    n = db.replace_day_bookings(ws["id"], d, body.branch.strip(), {"completed": body.completed, "no_show": body.no_show,
                                                                     "cancelled": body.cancelled})
    return {"saved": n, "day": d.isoformat()}


@app.post("/bookings/sample")
def bookings_sample(x_workspace_key: Optional[str] = Header(default=None)):
    ws = _need_ws(x_workspace_key)
    db.clear_bookings(ws["id"])
    rows = sample_bookings.build()
    for r in rows:
        r["customer"] = noshow.customer_key(r["customer"])
    return db.upsert_bookings(ws["id"], rows, "sample")


@app.delete("/bookings")
def bookings_clear(x_workspace_key: Optional[str] = Header(default=None)):
    ws = _need_ws(x_workspace_key)
    return {"deleted": db.clear_bookings(ws["id"])}


@app.get("/bookings/dashboard")
def bookings_dashboard(currency: str = "AED", x_workspace_key: Optional[str] = Header(default=None)):
    ws = _need_ws(x_workspace_key)
    rows = db.booking_rows(ws["id"])
    if not rows:
        return {"has_bookings": False}
    today = date.today()
    data = {"has_bookings": True, "summary": noshow.summary(rows, today),
            "forecast": noshow.bookings_forecast(rows, today),
            "model": _cached(f"noshow-{today}", ws["id"], rows, lambda: noshow.analyse(rows, today)),
            "sample": all(r["source"] == "sample" for r in rows), "sources": sorted({r["source"] for r in rows})}
    r = fx.rates()
    rate = r["rates"].get(currency.upper(), 1.0)
    for w in ("last_30", "before"):
        data["summary"][w]["lost"] = round(data["summary"][w]["lost"] * rate, 2)
    if data["model"].get("upcoming"):
        data["model"] = {**data["model"], "upcoming": [{**u, "price": round(u["price"] * rate, 2) if u.get("price") else None}
                                                      for u in data["model"]["upcoming"]]}
    data["currency"] = currency.upper() if currency.upper() in r["rates"] else "AED"
    return data


# ---------- reviews that arrive by themselves ----------

class LinkIn(BaseModel):
    branch: str = Field("", max_length=120)
    name: str = Field(..., min_length=1, max_length=160)
    address: str = Field("", max_length=240)


async def _refresh_branch(ws: dict, branch: dict) -> dict:
    """Fetch the branch's newest Google reviews and keep only the ones GulfMix hasn't seen, so history builds up."""
    place = branch.get("place") or {}
    got = await google_reviews.fetch(place["name"], place.get("address", ""))
    seen = {r["text"].strip() for r in db.my_reviews(ws["id"], ws.get("business", ""))}
    new = [r for r in got["reviews"] if r["text"].strip() not in seen]
    if not new:
        return {"branch": branch["name"], "new": 0, "place": got["place"]}
    label = f"{ws.get('business') or place['name']} {branch['name']} (Google reviews, {date.today().isoformat()})"
    await _analyze_many([r["text"] for r in new], ws["key"], label, "", dates=[_parse_day(r["date"]) for r in new],
                        branch=branch["name"], replied=[r.get("replied") for r in new])
    return {"branch": branch["name"], "new": len(new), "place": got["place"]}


@app.post("/reviews/link")
async def reviews_link(body: LinkIn, x_workspace_key: Optional[str] = Header(default=None)):
    """Link a branch to its Google listing and bring in its reviews now. After that they refresh every week."""
    ws = _need_ws(x_workspace_key)
    company = db.company(ws)
    branches = company["branches"] or [{"name": body.branch or company["name"] or "Main", "area": ""}]
    target = next((b for b in branches if b["name"] == body.branch), branches[0])
    target["place"] = {"name": body.name.strip(), "address": body.address.strip()}
    try:
        res = await _refresh_branch(ws, target)
    except google_reviews.ReviewsError as e:
        raise HTTPException(503, str(e))
    target["place"] = {"name": res["place"]["name"], "address": res["place"].get("address") or body.address}
    db.update_company(ws["id"], branches=branches)
    return res


@app.post("/reviews/refresh")
async def reviews_refresh(x_workspace_key: Optional[str] = Header(default=None)):
    ws = _need_ws(x_workspace_key)
    linked = [b for b in db.company(ws)["branches"] if b.get("place")]
    if not linked:
        raise HTTPException(400, "Link a branch to its Google listing first.")
    out = []
    for b in linked:
        try:
            out.append(await _refresh_branch(ws, b))
        except google_reviews.ReviewsError as e:
            raise HTTPException(503, str(e))
    return {"branches": out, "new": sum(o["new"] for o in out)}


# ---------- emails GulfMix sends by itself ----------

@app.post("/tasks/daily")
async def tasks_daily(x_tasks_token: Optional[str] = Header(default=None)):
    """Called every morning by the GitHub Actions schedule: alerts, Monday reports, weekly review refresh."""
    expected = os.getenv("TASKS_TOKEN", "").strip()
    if not expected or not x_tasks_token or not secrets.compare_digest(expected, x_tasks_token.strip()):
        raise HTTPException(403, "Wrong or missing task token.")
    _need_db()
    pending = []

    def refresh(ws):
        linked = [b for b in db.company(ws)["branches"] if b.get("place")]
        if linked and google_reviews.enabled():
            pending.append(ws)
            return {"queued": len(linked)}
        return {"skipped": "no Google listing linked"}
    report = await asyncio.get_running_loop().run_in_executor(None, lambda: notify.run_daily(refresh_reviews=refresh))
    try:
        report["old_demos_deleted"] = db.delete_old_demos()
    except Exception as e:
        print("Demo cleanup failed:", e)
    for ws in pending:
        for b in [b for b in db.company(ws)["branches"] if b.get("place")]:
            try:
                await _refresh_branch(ws, b)
            except Exception as e:
                print("Review refresh failed for", ws.get("business"), b["name"], e)
    return report


@app.post("/notifications/test")
def notifications_test(authorization: Optional[str] = Header(default=None), x_workspace_key: Optional[str] = Header(default=None)):
    """Send last week's report to me now, to see what the Monday email looks like."""
    user = _need_user(authorization)
    ws = _need_ws(x_workspace_key)
    if not db.role_of(ws["id"], user["id"]):
        raise HTTPException(403, "You're not in this company.")
    res = notify.weekly_for(ws, [user["email"]], force=True)
    if res.get("reason"):
        raise HTTPException(400, f"Nothing to send yet: {res['reason']}.")
    return {**res, "to": user["email"], "email_ready": mailer.enabled()}


# ---------- export ----------

@app.get("/export/sales.xlsx")
def export_xlsx(currency: str = "AED", x_workspace_key: Optional[str] = Header(default=None)):
    """Everything in one Excel file: daily sales, weeks by branch, forecast, unusual days, products and reviews."""
    from io import BytesIO
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from fastapi.responses import StreamingResponse
    ws = _need_ws(x_workspace_key)
    rows = db.sales_rows(ws["id"])
    if not rows:
        raise HTTPException(400, "Add sales first.")
    r = fx.rates()
    cur = currency.upper() if currency.upper() in r["rates"] else "AED"
    rate = r["rates"][cur]
    reviews = db.my_dated_reviews(ws["id"], ws.get("business", ""))
    dash = sales.dashboard(rows, reviews)
    wb = Workbook()

    def sheet(title, header, data, first=False):
        sh = wb.active if first else wb.create_sheet()
        sh.title = title
        sh.append(header)
        for c in sh[1]:
            c.font = Font(bold=True)
        for d in data:
            sh.append(d)
        for col in sh.columns:
            sh.column_dimensions[col[0].column_letter].width = max(12, min(48, max(len(str(c.value or "")) for c in col) + 2))
        sh.freeze_panes = "A2"

    sheet("Daily sales", ["Date", "Branch", "Channel", f"Sales ({cur})", "Orders"],
          [[x["day"], x["branch"], x["channel"], round(x["amount"] * rate, 2), x["orders"]] for x in sorted(rows, key=lambda x: (x["day"], x["branch"]))], first=True)
    weekly = defaultdict(float)
    for x in rows:
        weekly[(x["day"] - timedelta(days=x["day"].weekday()), x["branch"] or "All")] += x["amount"]
    sheet("Weekly by branch", ["Week starting", "Branch", f"Sales ({cur})"],
          [[w, b, round(v * rate, 2)] for (w, b), v in sorted(weekly.items())])
    fc = dash.get("forecast", {})
    if fc.get("available"):
        sheet("Forecast", ["Week starting", f"Expected sales ({cur})"], [[f["week"], round(f["amount"] * rate, 2)] for f in fc["weekly"]])
    found = anomalies.find(rows, reviews) if len({x["day"] for x in rows}) >= anomalies.MIN_DAYS else {}
    if found.get("available"):
        sheet("Unusual days", ["Date", f"Actual ({cur})", f"Expected ({cur})", "Difference %", "Around then"],
              [[a["day"], round(a["actual_amount"] * rate, 2), round(a["expected_amount"] * rate, 2), a["gap_pct"], ", ".join(a["reasons"])] for a in found["all"]])
    prods = db.product_rows(ws["id"])
    if prods:
        sheet("Products", ["Date", "Branch", "Product", "Quantity", f"Sales ({cur})"],
              [[p["day"], p["branch"], p["product"], p["quantity"], round(p["amount"] * rate, 2)] for p in sorted(prods, key=lambda p: p["day"])])
    mine = db.my_reviews(ws["id"], ws.get("business", ""))
    if mine:
        sheet("Reviews", ["Date", "Branch", "Review", "Sentiment", "Topic", "Replied"],
              [[m.get("date") or "", m.get("branch") or "", m["text"], m["sentiment"], m.get("topic") or "",
                "yes" if m.get("replied") else "no" if m.get("replied") is not None else ""] for m in mine])
    buf = BytesIO(); wb.save(buf); buf.seek(0)
    name = re.sub(r"[^A-Za-z0-9 _-]", "", ws.get("business") or "GulfMix").strip() or "GulfMix"
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="{name} sales.xlsx"'})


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


def _is_admin_email(email) -> bool:
    """GulfMix staff (you), from ADMIN_EMAILS (comma-separated). Only they check reviews to train and measure the model."""
    admins = {e.strip().lower() for e in os.getenv("ADMIN_EMAILS", "").split(",") if e.strip()}
    return bool(email) and email.strip().lower() in admins


def _need_admin(authorization: Optional[str]):
    user = _need_user(authorization)
    if not _is_admin_email(user.get("email")):
        raise HTTPException(403, "Only GulfMix staff can do this (ADMIN_EMAILS).")
    return user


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
    return {"user": {**user, "is_admin": _is_admin_email(user.get("email"))},
            "companies": [{"name": c["name"] or "Unnamed company", "role": c["role"], "key": c["key"]} for c in companies],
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
    return _signed_in(user, x_workspace_key)


def _signed_in(user, x_workspace_key):
    """After any sign-in: join a company that invited you, keep this browser's trial data, or start a new company."""
    joined = None
    for ws_id in db.take_invites(user["email"]):
        db.add_member(ws_id, user["id"], "staff")
        joined = joined or ws_id
    if not db.memberships(user["id"]):
        trial = db.get_workspace(x_workspace_key or "") if x_workspace_key else None
        is_demo = bool(trial) and (trial.get("business") or "").startswith("Demo:")    # never keep demo data as your company
        if trial and not is_demo and db.member_count(trial["id"]) == 0:
            db.add_member(trial["id"], user["id"], "owner")
            joined = trial["id"]
        else:
            ws = db.create_workspace("")
            new = db.get_workspace(ws["key"])
            db.add_member(new["id"], user["id"], "owner")
            joined = new["id"]
    token = db.new_session(user["id"])
    return {"session": token, **_me_payload(user, joined)}


class EmailIn(BaseModel):
    email: str = Field(..., min_length=5, max_length=200)


class CodeIn(BaseModel):
    email: str = Field(..., min_length=5, max_length=200)
    code: str = Field(..., min_length=6, max_length=6)


def _clean_email(e: str) -> str:
    import re
    e = e.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-z]{2,}", e):
        raise HTTPException(400, "That doesn't look like an email address.")
    return e


@app.post("/auth/email/start")
def email_start(body: EmailIn):
    """Emails a 6-digit code. One code a minute and five an hour per email, so nobody can flood an inbox."""
    _need_db()
    email = _clean_email(body.email)
    if db.codes_sent_recently(email, 1):
        raise HTTPException(429, "A code was just sent. Wait a minute before asking for another.")
    if len(db.codes_sent_recently(email, 60)) >= 5:
        raise HTTPException(429, "Too many codes for this email. Try again in an hour.")
    import secrets
    code = f"{secrets.randbelow(1_000_000):06d}"
    db.save_code(email, code)
    try:
        sent = mailer.send_code(email, code)
    except Exception as e:
        print("Sending the code failed:", e)
        raise HTTPException(502, mailer.explain(e))
    return {"sent": sent, "email": email}


@app.post("/auth/email/verify")
def email_verify(body: CodeIn, x_workspace_key: Optional[str] = Header(default=None)):
    _need_db()
    email = _clean_email(body.email)
    result = db.check_code(email, body.code)
    if result == "wrong":
        raise HTTPException(400, "That code isn't right. Check the email and try again.")
    if result == "locked":
        raise HTTPException(429, "Too many wrong tries. Ask for a new code.")
    if result == "expired":
        raise HTTPException(400, "That code has expired. Ask for a new one.")
    user = db.upsert_user(f"email:{email}", email, "", "")
    return _signed_in(user, x_workspace_key)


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
    if _db_ready():
        db.end_session(_bearer(authorization))
    return {"ok": True}


class CompanyIn(BaseModel):
    name: Optional[str] = Field(None, max_length=120)
    business_type: Optional[str] = Field(None, max_length=40)
    currency: Optional[str] = Field(None, max_length=3)
    branches: Optional[List[dict]] = None
    review_sources: Optional[List[str]] = None
    setup_done: Optional[bool] = None
    bookings: Optional[bool] = None
    notify_weekly: Optional[bool] = None
    notify_alerts: Optional[bool] = None
    targets: Optional[dict] = None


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
    if fields.get("setup_done") and not db.member_count(ws["id"]):
        raise HTTPException(401, "Sign in to set up your company. It keeps your data safe and on every device.")
    if "business_type" in fields and fields["business_type"] not in BUSINESS_TYPES:
        raise HTTPException(400, "Unknown business type.")
    if "currency" in fields and fields["currency"].upper() not in ("AED", "USD", "INR"):
        raise HTTPException(400, "Choose AED, USD or INR.")
    if fields.get("setup_done") and not ws.get("setup_done"):
        db.park_test_reviews(ws["id"])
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


# ---------- People checking reviews: corrections, live accuracy, training data ----------

TARGET_ACCURACY = 0.70


class CheckIn(BaseModel):
    sentiment: str = Field(..., pattern="^(negative|neutral|positive)$")


@app.post("/my-reviews/{review_id}/check")
def check_review(review_id: int, body: CheckIn, x_workspace_key: Optional[str] = Header(default=None),
                 authorization: Optional[str] = Header(default=None)):
    """GulfMix staff say what a review really is ("right" confirms the model, or a different answer corrects it).
    The review's sentiment changes everywhere, and the check is kept to measure the model on real reviews."""
    _need_admin(authorization)
    ws = _need_ws(x_workspace_key)
    out = db.check_review(ws["id"], review_id, body.sentiment)
    if not out:
        raise HTTPException(404, "That review wasn't found.")
    return {"ok": True, **out}


def _macro_f1(gold, pred):
    f1s = []
    for l in model_mod.DEFAULT_LABELS:
        tp = sum(g == p == l for g, p in zip(gold, pred))
        fp = sum(p == l != g for g, p in zip(gold, pred))
        fn = sum(g == l != p for g, p in zip(gold, pred))
        if tp + fp + fn:
            f1s.append(2 * tp / (2 * tp + fp + fn))
    return round(sum(f1s) / len(f1s), 3) if f1s else None


def accuracy_report(rows: list) -> dict:
    """How right the sentiment reading is on reviews people checked: the model at the time, the model running now,
    and the keyword rules, on exactly the same reviews."""
    n = len(rows)
    if not n:
        return {"checked": 0, "target": TARGET_ACCURACY}
    gold = [r["sentiment"] for r in rows]
    texts = [r["text"] for r in rows][:3000]
    now = [model_mod.DEFAULT_LABELS[max(range(3), key=lambda i: p[i])] for p in MODEL.predict(texts)]
    kw = [model_mod.DEFAULT_LABELS[max(range(3), key=lambda i: p[i])] for p in model_mod.DemoModel().predict(texts)]
    at_time = [r["model_sentiment"] for r in rows]

    def score(pred):
        g = gold[:len(pred)]
        acc = sum(a == b for a, b in zip(g, pred)) / len(pred)
        return {"accuracy": round(acc, 3), "macro_f1": _macro_f1(g, pred)}

    styles = {}
    for st in sorted({r["style"] for r in rows}):
        idx = [i for i, r in enumerate(rows[:len(now)]) if r["style"] == st]
        if len(idx) >= 10:
            styles[st] = {"checked": len(idx), "accuracy": round(sum(gold[i] == now[i] for i in idx) / len(idx), 3)}
    cur = score(now)
    # with few checks the accuracy can move a lot: a rough 95% range so nobody reads too much into 20 reviews
    import math
    half = 1.96 * math.sqrt(max(cur["accuracy"] * (1 - cur["accuracy"]), 1e-9) / len(now))
    return {"checked": n, "target": TARGET_ACCURACY, "corrected": sum(a != b for a, b in zip(at_time, gold)),
            "model_now": {**cur, "name": MODEL.name, "low": round(max(0, cur["accuracy"] - half), 3),
                          "high": round(min(1, cur["accuracy"] + half), 3)},
            "model_at_the_time": score(at_time), "keyword_rules": score(kw), "by_style": styles,
            "meets_target": cur["accuracy"] >= TARGET_ACCURACY and n >= 50,
            "enough": n >= 50}


@app.get("/my-reviews/checked")
def checked_stats(x_workspace_key: Optional[str] = Header(default=None), authorization: Optional[str] = Header(default=None)):
    _need_admin(authorization)
    ws = _need_ws(x_workspace_key)
    return accuracy_report(db.checked_reviews(ws["id"]))


def _labels_csv(rows, filename):
    from fastapi.responses import StreamingResponse
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["text", "sentiment", "model_sentiment", "style", "topic"])
    for r in rows:
        w.writerow([r["text"], r["sentiment"], r["model_sentiment"], r["style"], r["topic"]])
    return StreamingResponse(io.BytesIO(buf.getvalue().encode("utf-8")), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@app.get("/my-reviews/checked.csv")
def checked_csv(x_workspace_key: Optional[str] = Header(default=None), authorization: Optional[str] = Header(default=None)):
    """This company's checked reviews, to train and test GulfMix's model in Colab (GulfMix_Distill.ipynb)."""
    _need_admin(authorization)
    ws = _need_ws(x_workspace_key)
    return _labels_csv(db.checked_reviews(ws["id"]), "checked_reviews.csv")


@app.get("/labels/all.csv")
def all_labels_csv(x_tasks_token: Optional[str] = Header(default=None), authorization: Optional[str] = Header(default=None)):
    """Checked reviews from every company (not demo or sample data), for GulfMix staff to train on.
    Signed in as an admin, or the X-Tasks-Token header."""
    expected = os.getenv("TASKS_TOKEN", "").strip()
    if not (expected and x_tasks_token and secrets.compare_digest(expected, x_tasks_token.strip())):
        _need_admin(authorization)
    _need_db()
    return _labels_csv(db.checked_reviews(None), "checked_reviews.csv")


@app.get("/admin/label-queue")
def admin_label_queue(limit: int = 20, authorization: Optional[str] = Header(default=None)):
    """Reviews nobody has checked yet, from every client company (not demo or sample data), in random order.
    Mostly Arabizi and Arabic first: that's where the model needs real examples most."""
    _need_admin(authorization)
    _need_db()
    return {"reviews": db.label_queue(max(1, min(limit, 50))), "accuracy": accuracy_report(db.checked_reviews(None))}


class AdminLabelIn(BaseModel):
    sentiment: str = Field(..., pattern="^(negative|neutral|positive|skip)$")


@app.post("/admin/label/{review_id}")
def admin_label(review_id: int, body: AdminLabelIn, authorization: Optional[str] = Header(default=None)):
    _need_admin(authorization)
    _need_db()
    if body.sentiment == "skip":
        return {"ok": True}
    if not db.check_review(None, review_id, body.sentiment):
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


class ManualSaleIn(BaseModel):
    day: str
    amount: float = Field(..., ge=0, le=100_000_000)
    branch: str = Field("", max_length=120)
    channel: str = Field("", max_length=40)
    orders: Optional[int] = Field(None, ge=0, le=1_000_000)
    currency: str = "AED"


@app.post("/sales/manual")
def sales_manual(body: ManualSaleIn, x_workspace_key: Optional[str] = Header(default=None)):
    """For small shops without a till that exports: type one day's sales. Saving the same day again replaces it."""
    ws = _need_ws(x_workspace_key)
    day = _parse_day(body.day)
    if not day:
        raise HTTPException(400, "Choose a date.")
    if day > date.today():
        raise HTTPException(400, "That date is in the future.")
    rate = fx.rates()["rates"].get(body.currency.upper())
    if not rate:
        raise HTTPException(400, "Choose AED, USD or INR.")
    db.upsert_sales(ws["id"], [{"day": day, "branch": body.branch.strip(), "channel": sales._channel(body.channel),
                                "amount": body.amount / rate, "orders": body.orders}], "manual")
    return {"saved": True, "day": day.isoformat()}


def _warm_demo():
    """Right after the server starts, open the demo once in the background and throw it away. The trained models stay
    in memory, so the first real visitor's demo opens in a second or two instead of training everything."""
    try:
        if not _db_ready():
            return
        async def go():
            d = await start_demo()
            key = d["workspace_key"]
            await sales_dashboard("AED", key)
            await sales_ml("AED", key)
            bookings_dashboard("AED", key)
            return db.get_workspace(key)["id"]
        ws_id = asyncio.run(go())
        db.delete_workspaces([ws_id])
        print("Demo ready (models trained in the background).")
    except Exception as e:
        print("Demo warm-up skipped:", e)


@app.on_event("startup")
def _start_warmup():
    if os.getenv("WARM_DEMO", "1") != "0":
        import threading
        threading.Thread(target=_warm_demo, daemon=True).start()
