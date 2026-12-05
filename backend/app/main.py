"""GulfMix Sentiment API.

Run locally:   uvicorn app.main:app --reload --port 8000
Docs:          http://localhost:8000/docs
"""
import io
import os
from collections import Counter

import pandas as pd
from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

load_dotenv()

from . import ai  # noqa: E402  (needs env loaded first)
from .model import LABELS, load_model  # noqa: E402
from .text_utils import detect_style, tokens_with_script  # noqa: E402

app = FastAPI(title="GulfMix Sentiment API", version="1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in os.getenv("FRONTEND_ORIGIN", "*").split(",")],
    allow_methods=["*"], allow_headers=["*"],
)

MODEL, DEMO = load_model()
MAX_BATCH = int(os.getenv("MAX_BATCH", "2000"))


class ReviewIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)


class BatchIn(BaseModel):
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
    return {"status": "ok", "model": MODEL.name, "demo_mode": DEMO, "ai_enabled": ai.ai_enabled()}


@app.post("/analyze")
async def analyze(body: ReviewIn):
    text = body.text.strip()
    probs = MODEL.predict([text])[0]
    topic = (await ai.topics_for([text]))[0]
    return {**_result(text, probs, topic), "tokens": tokens_with_script(text), "demo_mode": DEMO}


async def _analyze_many(texts):
    texts = [str(t).strip() for t in texts if str(t).strip() and str(t).lower() != "nan"][:MAX_BATCH]
    if not texts:
        raise HTTPException(400, "No reviews found. Make sure your file has a column called 'text' or 'review'.")
    probs = MODEL.predict(texts)
    topics = await ai.topics_for(texts)
    rows = [_result(t, p, tp) for t, p, tp in zip(texts, probs, topics)]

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


@app.post("/analyze-batch")
async def analyze_batch(body: BatchIn):
    return await _analyze_many(body.texts)


@app.post("/analyze-csv")
async def analyze_csv(file: UploadFile = File(...)):
    raw = (await file.read()).decode("utf-8-sig", errors="ignore")
    names = ("text", "review", "reviews", "comment", "comments")
    try:
        df = pd.read_csv(io.StringIO(raw))
        col = next((c for c in df.columns if str(c).strip().lower() in names), None)
        if col is None:
            raise HTTPException(400, f"No 'text' or 'review' column found. Columns in your file: {list(df.columns)}")
        texts = df[col].tolist()
    except HTTPException:
        raise
    except Exception:
        # single-column file with unquoted commas: treat every line as one review
        lines = [l.strip() for l in raw.splitlines() if l.strip()]
        if lines and lines[0].strip().lower() in names:
            lines = lines[1:]
        texts = lines
    return await _analyze_many(texts)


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
