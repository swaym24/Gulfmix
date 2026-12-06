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

## Companies, sign-in and tabs

- **Overview**: the company at a glance: negative reviews this month, reviews waiting for a reply, the main complaint,
  sales and insights. A new company sees a two-minute setup (name, type, currency, branches, review sources, competitors, team).
- **Reviews**: only the company's own reviews (Google, delivery apps, booking sites), with replied / not replied,
  reply suggestions and filters. Competitors live in **History**. A *private company* (no public reviews) has no Reviews tab.
- **Weekly report**: purely sales: the week against last week and last year, by branch, channel and day, next week's estimate,
  an AI summary and an "Ask about your sales" box that answers only from the company's own numbers.
- **Search** (top right): a business name shows one best match; "cafés in JLT" lists places in an area; filter by type.

**Sign in with Google** (free): Google Cloud console > APIs & Services > Credentials > Create credentials > OAuth client ID >
Web application. Add `http://localhost:5173` and your Render site under *Authorised JavaScript origins*. Put the client ID in
`backend/.env` as `GOOGLE_CLIENT_ID` and in `frontend/.env.local` as `VITE_GOOGLE_CLIENT_ID` (and both on Render).
**Sign in with an emailed code**: people type their email and get a 6-digit code (valid 10 minutes, one use, 5 wrong tries
lock it, one code a minute). Set `SMTP_*` in `backend/.env` (Gmail with an app password works). Without SMTP settings the
code is printed in the backend terminal, which is fine on your laptop. Google and email sign-in with the same address are one account.

The owner invites staff by email; they sign in (Google or emailed code) and join the same company. Removing someone changes the
company's private code so their old copy stops working. People can still try GulfMix without an account.

## Sales next to reviews (Sales tab)

Put a business's sales next to its reviews: weekly sales as a line, % negative reviews as bars, plain-word insights,
which branch to act on first, and a 12-month and 2-year revenue estimate. Money shows in AED, USD or INR.

**Getting sales in**
0. **Type in a day's sales** (small shops without a till that exports): date, amount, optional orders and type. Same day again replaces it.
1. **Upload a CSV** from any POS (Foodics, Square, Lightspeed, Excel). It needs a date and a sales column; branch,
   orders and channel (dine-in, delivery) are optional. Daily totals or a list of single orders both work.
2. **Connect Foodics** (optional): the restaurant signs in once and daily sales sync by themselves. Email Foodics
   support for a developer app (read-only orders and branches, redirect URL `https://<your-api>/integrations/foodics/callback`),
   then set the `FOODICS_*` and `FRONTEND_URL` settings. Test in the Foodics sandbox before using it with clients.
3. **Try sample data**: 15 months for a made-up two-branch café, removable with one click.

**How the numbers work** (backend/app/sales.py, numpy only, repeatable)
- Insights compare weeks when a complaint rose with the weeks around them, so seasons don't mislead.
  They say sales and complaints *moved together*, never that one caused the other.
- Branches compare the last 4 weeks with the same weeks last year (or the 4 weeks before) and with the other branches.
- Forecast: with more than a year of data, year-on-year growth applied to the last 52 weeks; with less, a damped trend
  capped at 20% a year. Ranges are the 10th to 90th percentile of 2,000 simulated futures.
- USD uses the fixed peg (3.6725 AED); INR uses the daily European Central Bank rate from frankfurter.app.

Review dates are kept from Google reviews, Google Takeout and CSV files with a date column, so trends line up with sales.

## The machine-learning models

| Model | What it does | Method | Notebook |
|---|---|---|---|
| Sentiment | negative / neutral / positive in English, Arabic, Arabizi, mixed | fine-tuned XLM-RoBERTa, ONNX | `GulfMix.ipynb` |
| Review topics | food, delivery, price, staff, service, app, network, cleanliness, waiting time | hashed char n-gram TF-IDF + logistic regression | `GulfMix_Topics.ipynb` |
| Sales forecast | next two years, weekly, with a range | LightGBM quantile models + UAE calendar (Ramadan, Eid, paydays) | `GulfMix_Sales_ML.ipynb` |
| Growth pace | "if sales keep this pace" from 3+ weeks | damped Theil-Sen trend / year-on-year | `GulfMix_Sales_ML.ipynb` |
| What complaints cost | % sales per +10 points of complaints by topic, what-if | daily regression with branch and calendar controls, block bootstrap | `GulfMix_Sales_ML.ipynb` |
| Unusual days | anomaly detection on daily sales | out-of-fold LightGBM + robust z-scores | `GulfMix_Sales_ML.ipynb` |
| No-show risk | chance each booking won't turn up, with reasons | LightGBM classifier + SHAP, time-split evaluation | `GulfMix_NoShow.ipynb` |

Each model is trained per business on its own data where possible, tested on data it hasn't seen, and only used when it
beats a simple rule. Insights > Models shows each one's status and accuracy for the current company.
The topic model is optional: run `GulfMix_Topics.ipynb`, which uploads `topic_model.npz` to the Hugging Face repo in
`MODEL_ID`; the backend loads it at start (or set `TOPIC_MODEL_PATH`). It's only used if it beat the keyword rules on
human-written reviews.

## Appointments (salons, clinics, spas, hotels)
Tick "We take appointments or bookings" in company setup to get the Appointments tab. Bookings come from an export
of your booking app (CSV: date, time, status, client, service, staff, branch, price, booked on), or staff typing each
day's counts. Client phones and emails are hashed before saving.

## Data and credits

- Business details on the Business page come from OpenStreetMap via Nominatim (© OpenStreetMap contributors, ODbL). Free, no key; the backend keeps to 1 request per second and caches results for a day.

- **TUNIZI** — Tunisian Arabizi sentiment dataset, Fourati et al., CC BY 4.0
- **Tweet Sentiment Multilingual** (CardiffNLP) — used for the prototype only (no licence stated)
- **Gulf seed set** — our own test reviews, drafted with AI and checked by native Gulf Arabic speakers
- Base model **XLM-RoBERTa** (MIT licence)

## Limits

The Gulf Arabizi test set is still small, spelling varies a lot between people, and sarcasm is hard for any model. Results are estimates; check important reviews yourself.
