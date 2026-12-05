# GulfMix — understand every customer review

GulfMix reads customer reviews the way people in the UAE actually write them — **English, Arabic script, Arabizi** (`wayed zain`, `7abibi`) **or all three mixed** — and tells a business how customers feel, what they're talking about, and how to reply.

- **Check a review:** sentiment, confidence, writing style and topic, with each word highlighted by script
- **All reviews:** upload a CSV → % negative, feelings per topic, how customers write, the reviews to answer first
- **Weekly report:** an AI-written summary with three actions for next week
- **Suggested replies** in the customer's own language style

## How it works

| Part | Tech |
|---|---|
| Sentiment model | XLM-RoBERTa fine-tuned in Colab (`notebooks/01_gulfmix_foundation.ipynb`) |
| Writing-style detection & Arabizi normalisation | Rule-based (`backend/app/text_utils.py`) |
| Topics, replies, weekly report | LLM via any OpenAI-compatible API (Groq free tier by default) |
| API | FastAPI (`backend/`) |
| Frontend | React + Vite + Tailwind (`frontend/`) |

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

**Option A — Hugging Face Hub (needed for deployment).** In the last cell of the Colab notebook, uncomment the `push_to_hub` lines and set your username. Then in `backend/.env`:

```
MODEL_ID=your-hf-username/gulfmix-sentiment
HF_TOKEN=hf_...        # only if the repo is private
```

**Option B — local folder.** Download `gulfmix_model` from Google Drive into the project and set `MODEL_ID=../gulfmix_model`.

Restart the backend. `/health` should now show your model name and `"demo_mode": false`.

## 3. Turn on the AI (free)

1. Sign up at https://console.groq.com (no card needed) → **API Keys** → **Create API key**
2. Paste it in `backend/.env`: `LLM_API_KEY=gsk_...`
3. Check which models your account can use in the Groq console and set `LLM_MODEL` if needed.
4. Restart the backend. The header should say **Model and AI ready**.

To use another provider later, change `LLM_BASE_URL`, `LLM_MODEL` and `LLM_API_KEY`. No code changes.

---

## 4. Deploy (free)

### Push to GitHub

```bash
git init
git add .
git commit -m "GulfMix first version"
git branch -M main
git remote add origin https://github.com/swaym24/gulfmix.git
git push -u origin main
```

`.gitignore` already keeps `.env`, `node_modules` and model files out of GitHub.

### Backend → Hugging Face Spaces

1. https://huggingface.co/new-space → name `gulfmix-api` → SDK **Docker** → **Blank** → Create.
2. Upload everything inside `backend/` (the `app` folder, `Dockerfile`, `requirements.txt`, and `backend/README.md`, which tells Spaces how to run it).
3. Space **Settings → Variables and secrets**, add:
   - `MODEL_ID` = `your-hf-username/gulfmix-sentiment`
   - `LLM_API_KEY` = your Groq key (as a **secret**)
   - `HF_TOKEN` (secret, only if the model is private)
   - `FRONTEND_ORIGIN` = your Vercel URL (add it after step below; use `*` until then)
4. Wait for the build. Your API is at `https://your-hf-username-gulfmix-api.hf.space` — check `/health`.

> Free Spaces sleep after a while without visitors. The first request after that takes ~1 minute to wake up.

### Frontend → Vercel

1. https://vercel.com/new → import the `gulfmix` repo.
2. **Root Directory:** `frontend`. Framework: **Vite** (auto-detected).
3. **Environment Variables:** `VITE_API_URL` = your Space URL from above.
4. Deploy. Then put the Vercel URL into the Space's `FRONTEND_ORIGIN` and restart the Space.

---

## Data and credits

- **TUNIZI** — Tunisian Arabizi sentiment dataset, Fourati et al., CC BY 4.0
- **Tweet Sentiment Multilingual** (CardiffNLP) — used for the prototype only (no licence stated)
- **Gulf seed set** — our own test reviews, drafted with AI and checked by native Gulf Arabic speakers
- Base model **XLM-RoBERTa** (MIT licence)

## Limits

The Gulf Arabizi test set is still small, spelling varies a lot between people, and sarcasm is hard for any model. Results are estimates; check important reviews yourself.
