"""The AI layer: topics, reply suggestions and weekly summaries.

Works with any OpenAI-compatible API. Default is Groq's free tier.
To switch provider, change LLM_BASE_URL, LLM_MODEL and LLM_API_KEY in .env - no code changes.
Without an API key, topics fall back to keywords and the other features return a clear message.
"""
import json
import os
import re
import httpx

TOPICS = ["food", "delivery", "price", "staff", "service", "app", "network", "cleanliness", "waiting time", "other"]
TOPIC_KEYWORDS = {
    "food": "food akl ta3am burger coffee taste portion meal اكل الأكل طعم",
    "delivery": "delivery deliver driver order talab wesal late arrived توصيل الطلب وصل متأخر",
    "price": "price prices expensive cheap as3ar si3r ghali ghalya flous money سعر الأسعار غالي غالية",
    "staff": "staff employee waiter muwaththaf muwaththafa shabab rude friendly الموظفين الموظف",
    "service": "service khidma support customer khedma الخدمة خدمة",
    "app": "app application ta6beeg crash crashing login التطبيق تطبيق",
    "network": "network internet signal wifi net النت الشبكة",
    "cleanliness": "clean dirty nadheef wasakh نظيف وسخ",
    "waiting time": "wait waiting queue intidhar za7ma hold انتظار زحمة",
}
_KW = {t: set(ws.split()) for t, ws in TOPIC_KEYWORDS.items()}


def _cfg():
    return (os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/"),
            os.getenv("LLM_API_KEY", "").strip(),
            os.getenv("LLM_MODEL", "openai/gpt-oss-120b"))


def ai_enabled() -> bool:
    return bool(_cfg()[1])


def keyword_topic(text: str) -> str:
    words = set(re.findall(r"[\w؀-ۿ]+", text.lower()))
    best = max(_KW, key=lambda t: len(words & _KW[t]))
    return best if words & _KW[best] else "other"


FALLBACK_MODELS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]     # Groq's current models (late 2026)
_working_model: dict = {}                                            # model that worked, so we don't retry dead ones


async def _chat(system: str, user: str, max_tokens=800, json_mode=False) -> str:
    """One AI call. If the configured model has been retired by the provider (Groq retires models often), it moves
    on to a current one by itself, and every failure becomes a plain message instead of a server error."""
    base, key, model = _cfg()
    if not key:
        raise RuntimeError("The AI isn't switched on: add LLM_API_KEY to backend/.env (a free Groq key).")
    tried = []
    for m in dict.fromkeys([_working_model.get(model, model)] + [x for x in FALLBACK_MODELS if base.endswith("groq.com/openai/v1")]):
        body = {"model": m, "temperature": 0.3, "max_tokens": max_tokens,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if "gpt-oss" in m:                      # reasoning models: think briefly, and leave room for the answer
            body["reasoning_effort"] = "low"
            body["max_tokens"] = max_tokens + 1500
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        try:
            async with httpx.AsyncClient(timeout=60) as client:
                r = await client.post(f"{base}/chat/completions", json=body, headers={"Authorization": f"Bearer {key}"})
        except httpx.HTTPError as e:
            raise RuntimeError(f"Couldn't reach the AI service ({type(e).__name__}). Check your internet connection and try again.")
        if r.status_code == 200:
            content = (r.json()["choices"][0]["message"].get("content") or "").strip()
            if not content:
                raise RuntimeError("The AI sent back an empty answer. Try again.")
            if m != model:
                _working_model[model] = m
                print(f"AI: the model '{model}' isn't available any more, using '{m}'. Set LLM_MODEL={m} to skip this.")
            return content
        if r.status_code in (401, 403):
            raise RuntimeError("The AI key was refused: it may have been deleted or replaced. Make a new key at "
                               "console.groq.com > API Keys and put it in LLM_API_KEY (backend/.env and Render).")
        if r.status_code == 429:
            raise RuntimeError("The free AI limit was reached for now. Wait a minute and try again.")
        text = r.text.lower()
        if r.status_code in (400, 404) and "model" in text and any(w in text for w in ("decommission", "not found", "does not exist", "not exist", "deprecat")):
            tried.append(m)
            continue                            # retired model: try the next one
        raise RuntimeError(f"The AI service returned an error ({r.status_code}). Try again in a moment.")
    raise RuntimeError(f"The AI model isn't available ({', '.join(tried)}). Set LLM_MODEL=openai/gpt-oss-120b in backend/.env.")


async def topics_for(texts: list[str]) -> list[str]:
    """One topic per review: GulfMix's trained topic model when it's there, otherwise the LLM, otherwise keywords."""
    from . import topic_model
    m = topic_model.get()
    if m is not None and texts:
        return [t for t, _ in m.predict(texts)]
    if not ai_enabled() or not texts:
        return [keyword_topic(t) for t in texts]
    results = []
    for i in range(0, len(texts), 40):
        chunk = texts[i:i + 40]
        listing = "\n".join(f"{j}: {t}" for j, t in enumerate(chunk))
        system = ("You label customer reviews from the UAE. Reviews may be English, Arabic, Arabizi "
                  "(Arabic in Latin letters, numbers as letters: 3=ع 7=ح 5=خ 6=ط 9=ص) or mixed. "
                  f"Pick the main topic of each review from: {', '.join(TOPICS)}. "
                  'Answer only JSON: {"topics": ["...", ...]} in the same order.')
        try:
            data = json.loads(await _chat(system, listing, max_tokens=600, json_mode=True))
            got = [t if t in TOPICS else "other" for t in data.get("topics", [])]
            if len(got) != len(chunk):
                raise ValueError("length mismatch")
            results.extend(got)
        except Exception:
            results.extend(keyword_topic(t) for t in chunk)
    return results


async def suggest_reply(text: str, sentiment: str, business: str, tone: str) -> str:
    system = (f"You write short public replies to customer reviews for {business or 'a small business'} in the UAE. "
              f"Tone: {tone}. Reply in the same language style the customer used (English, Arabic, or Arabizi). "
              "2-3 sentences. Thank them, address the specific point, and for complaints offer a concrete next step "
              "(e.g. contact us on WhatsApp). Never invent discounts, refunds or facts. No hashtags. Plain text, no markdown.")
    reply = await _chat(system, f"Review ({sentiment}): {text}", max_tokens=250)
    return reply.replace("**", "").replace("__", "").strip()          # it's pasted on Google: no formatting marks


async def weekly_summary(reviews: list[dict], business: str) -> str:
    lines = "\n".join(f"- [{r.get('sentiment')}/{r.get('topic')}] {r.get('text')}" for r in reviews[:150])
    system = ("You are a customer-insights analyst for a small UAE business. Write a short report for the owner in "
              "plain English: 1) one-sentence overall picture, 2) top 3 complaints with how often they appear, "
              "3) what customers like, 4) three concrete actions for next week. Use short bullet points. "
              "Only use what is in the reviews.")
    return await _chat(system, f"Business: {business or 'our business'}\nReviews:\n{lines}", max_tokens=700)


LANGUAGES = ["English", "Arabic", "Hindi", "Urdu", "Marathi", "Malayalam", "Tamil", "Bengali", "Tagalog", "Russian", "French"]


_translated: dict = {}     # (language, text) -> translation: the same review is never sent to the AI twice


async def translate_many(texts: list[str], language: str = "English") -> list[str]:
    """Translations into `language`, same order. Arabizi is read as Gulf Arabic."""
    if language not in LANGUAGES:
        language = "English"
    if not texts:
        return []
    todo = list(dict.fromkeys(t for t in texts if (language, t) not in _translated))
    if todo:
        for t, tr in zip(todo, await _translate_now(todo, language)):
            _translated[(language, t)] = tr
        if len(_translated) > 20000:
            _translated.clear()
    return [_translated.get((language, t), t) for t in texts]


async def _translate_now(texts: list[str], language: str) -> list[str]:
    listing = "\n".join(f"{i}: {t}" for i, t in enumerate(texts))
    system = (f"Translate each customer review into natural, plain {language}, written in its usual script. "
              "Reviews may be Gulf Arabic, Arabizi "
              "(Arabic in Latin letters, numbers as letters: 3=ع 7=ح 5=خ 6=ط 9=ص 2=ء), Urdu, Hindi or mixed with English. "
              f"Keep the meaning and tone; do not add anything. If a review is already in {language}, return it unchanged. "
              'Answer only JSON: {"translations": ["...", ...]} in the same order.')
    data = json.loads(await _chat(system, listing, max_tokens=200 + 120 * len(texts), json_mode=True))
    out = [str(t) for t in data.get("translations", [])]
    if len(out) != len(texts):
        raise RuntimeError("The translation came back incomplete. Try again.")
    return out


async def explain_sales(facts: dict, business: str, currency: str = "AED") -> str:
    """Turns the already-calculated dashboard numbers into a short plan. The AI only rewords; it doesn't calculate."""
    system = ("You advise the owner of a small UAE food or hospitality business. You get numbers that were already "
              "calculated from their sales and customer reviews. Write: 1) two sentences on how the business is doing, "
              "2) the branch to act on first and why, 3) three concrete actions for the next month. Use short bullet points, "
              f"plain English, amounts in {currency}. Only use the numbers given. Say sales and complaints 'moved together'; "
              "never say complaints caused a sales change. Mention that forecasts are estimates.")
    return await _chat(system, f"Business: {business or 'our business'}\nFacts (JSON):\n{json.dumps(facts, default=str)[:6000]}",
                       max_tokens=600)


async def weekly_sales_summary(report: dict, business: str, currency: str = "AED") -> str:
    system = ("You write a short weekly sales update for the owner of a small UAE business. You get numbers that were "
              "already calculated. Write: 1) one sentence on the week, 2) what went up and what went down (branches, "
              "channels, days), 3) two or three things to try next week. Short bullet points, plain English, amounts in "
              f"{currency} with thousands separators. Only use the numbers given; don't invent any.")
    return await _chat(system, f"Business: {business or 'our business'}\nWeek (JSON):\n{json.dumps(report, default=str)[:6000]}",
                       max_tokens=500)


async def answer_sales_question(question: str, facts: dict, business: str, currency: str = "AED") -> str:
    system = ("You answer a UAE business owner's question about their own sales. You get facts that were already "
              "calculated from their data (totals, weekly and monthly sales, branches, channels, a forecast with a likely range). "
              "Answer in 2 to 5 short sentences in plain English, amounts in "
              f"{currency}. Use only these facts. For 'what if' questions, show the simple calculation you used. "
              "If the facts can't answer the question, say what data would be needed. Forecasts are estimates, not promises.")
    return await _chat(system, f"Business: {business or 'our business'}\nQuestion: {question}\nFacts (JSON):\n"
                               f"{json.dumps(facts, default=str)[:7000]}", max_tokens=450)
