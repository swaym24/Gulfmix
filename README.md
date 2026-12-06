# GulfMix — understand every customer review

GulfMix reads customer reviews the way people in the UAE actually write them — **English, Arabic script, Arabizi** (`wayed zain`, `7abibi`) **or all three mixed** — and tells a business how customers feel, what they're talking about, and how to reply.

- **Check a review:** sentiment, confidence, writing style and topic, with each word highlighted by script
- **All reviews:** upload a CSV → % negative, feelings per topic, how customers write, the reviews to answer first
- **Weekly report:** an AI-written summary with three actions for next week
- **Competitors:** analyse a competitor's public reviews (copied by hand from Google Maps) the same way as your own
- **Saved uploads:** keep results, reopen them and compare yourself with competitors (private code, no login)
- **Suggested replies** in the customer's own language style

## How it works

| Part | Tech |
|---|---|
| Sentiment model | **GulfMix**: XLM-RoBERTa fine-tuned on Gulf reviews (`notebooks/GulfMix.ipynb`; first experiments in `01_gulfmix_foundation.ipynb`) |
| Writing-style detection & Arabizi normalisation | Rule-based (`backend/app/text_utils.py`) |
| Topics, replies, weekly report | LLM via any OpenAI-compatible API (Groq free tier by default) |
| API | FastAPI + ONNX Runtime (`backend/`), hosted on Render |
| Database | PostgreSQL on Neon (free); a local SQLite file on your laptop |
| Frontend | React + Vite + Tailwind (`frontend/`), hosted on Render |

---

## 1. Run it on your laptop (VS Code)

Open the `gulfmix` folder in VS Code, then open two terminals (**Terminal → New Terminal**, then the **+** button).

### Terminal 1 — backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
uvicorn app.main:app --reload --port 8000
```

Check it: open http://localhost:8000/health. You should see `"status": "ok"`.
API docs (try every endpoint in the browser): http://localhost:8000/docs

> With an empty `.env` it runs in **demo mode** (a simple keyword model, AI off). Good enough to build the frontend.

### Terminal 2 — frontend

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.

---

## 2. Plug in your trained model

The server runs a small **8-bit ONNX** copy of the fine-tuned model (about 4x smaller, almost identical answers), so it fits in Render's free 512 MB.

1. In Colab, run **`notebooks/GulfMix.ipynb`** (the final GulfMix model) to the end. It uploads the model to `your-hf-username/GulfMix` (Hugging Face model repos are free).
2. In `backend/.env` set:

```
MODEL_ID=your-hf-username/GulfMix
```

3. Restart the backend. `/health` should show your model name and `"demo_mode": false`.

## 3. Turn on the AI (free)

1. Sign up at https://console.groq.com (no card needed) → **API Keys** → **Create API key**
2. Paste it in `backend/.env`: `LLM_API_KEY=gsk_...`
3. Check which models your account can use in the Groq console and set `LLM_MODEL` if needed.
4. Restart the backend. The header should say **Model and AI ready**.

To use another provider later, change `LLM_BASE_URL`, `LLM_MODEL` and `LLM_API_KEY`. No code changes.

---

## 3b. Database for saved uploads (free, Neon)

On your laptop nothing is needed: saved uploads go to a local file `backend/gulfmix.db`.

For the live site:
1. Sign up at https://neon.tech (no card) and create a project called `gulfmix`.
2. Click **Connect** and copy the connection string (`postgresql://...`).
3. Paste it as `DATABASE_URL` in Render (gulfmix-api → Environment). Tables are created automatically.

Treat this string like a password: never put it on GitHub.

## 4. Deploy on Render (free)

`render.yaml` describes both services, so Render sets everything up from GitHub.

1. Push your latest code to GitHub.
2. Go to https://render.com and **sign up with GitHub** (no card needed).
3. **New → Blueprint** → connect the `Gulfmix` repo → Render reads `render.yaml`.
4. It asks for two values:
   - `LLM_API_KEY` = your Groq key (or leave empty for now)
   - `MODEL_ID` = `your-hf-username/GulfMix` (or leave empty for demo mode)
   - `DATABASE_URL` = your Neon connection string
5. Click **Deploy Blueprint**. Two services build: **gulfmix-api** (backend, ~5 min) and **gulfmix** (website, ~2 min).
6. Open the **gulfmix** service → its URL (e.g. `https://gulfmix.onrender.com`) is your live app.
7. Optional, for security: in **gulfmix-api → Environment**, change `FRONTEND_ORIGIN` from `*` to your website URL.

> The free API sleeps after 15 minutes without visitors. The first request after that takes about a minute to wake it up; the header shows "API offline" until then. Refresh after a minute.

To change settings later (add the Groq key or your model): **gulfmix-api → Environment → edit → Save**. Render restarts it automatically.

## Automatic competitor reviews (optional, free)

Click **Analyse** in History (or on a Business page) and GulfMix fetches that business's newest Google reviews,
analyses them and saves them, with no copying.

1. Sign up free at [serpapi.com](https://serpapi.com) (no card). The free plan has 250 searches a month.
2. Copy your API key and add it to `backend/.env` as `SERPAPI_KEY=...` (and on Render: gulfmix-api, then Environment).
3. Restart the backend.

Each business uses 2 searches (about 125 businesses a month), and results are cached for 6 hours.
Without a key, or when the month's searches run out, GulfMix shows a paste box instead.
Note: SerpApi collects public Google reviews; check Google's terms before using this commercially.

## Data and credits

- Business details on the Business page come from OpenStreetMap via Nominatim (© OpenStreetMap contributors, ODbL). Free, no key; the backend keeps to 1 request per second and caches results for a day.

- **TUNIZI** — Tunisian Arabizi sentiment dataset, Fourati et al., CC BY 4.0
- **Tweet Sentiment Multilingual** (CardiffNLP) — used for the prototype only (no licence stated)
- **Gulf seed set** — our own test reviews, drafted with AI and checked by native Gulf Arabic speakers
- Base model **XLM-RoBERTa** (MIT licence)

## Limits

The Gulf Arabizi test set is still small, spelling varies a lot between people, and sarcasm is hard for any model. Results are estimates; check important reviews yourself.
