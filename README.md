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

**"Can't reach the API at http://localhost:8000"?** The backend isn't running in Terminal 1. Start it again:
`cd backend && source .venv/bin/activate && uvicorn app.main:app --reload --port 8000`.
If it says "Address already in use", an old copy is still running: `lsof -ti:8000 | xargs kill`, then start it again.
The server answers within a couple of seconds; the sentiment model loads in the background (the header shows
"Model loading" until it's ready), and if it can't be downloaded the server keeps running on the keyword rules.

### Terminal 2 — frontend

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.

---

## 2. Plug in your trained model

The full fine-tuned model (XLM-RoBERTa) needs about 1.6 GB of memory, and Render's free plan has 512 MB.
So the live server runs a **distilled** copy: a small, fast model trained to copy the full model's answers
(hashed character n-grams + logistic regression, under 1 MB, about 130 MB of memory for the whole server).

1. In Colab, run **`notebooks/GulfMix.ipynb`** (the full model) to the end. It uploads it to `your-hf-username/GulfMix`.
2. Run **`notebooks/GulfMix_Distill.ipynb`**. It teaches the small model from the full one and uploads
   `sentiment_small.npz` to the same repo, but only if it beats the keyword rules on the human-written Gulf test set.
   The notebook prints the small model's score next to the full model's so you can see what is lost.
3. In `backend/.env` set `MODEL_ID=your-hf-username/GulfMix`, and choose:
   - `SENTIMENT_MODEL=full` on your laptop (the full model, needs ~2 GB of memory)
   - `SENTIMENT_MODEL=small` on Render (already set in `render.yaml`)
4. Restart the backend. `/health` shows which model is running; Insights > Models shows its scores.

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
   - `BREVO_API_KEY` and `EMAIL_FROM` for emails (see "Emails" below)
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

## Emails: weekly report and unusual-day alerts (free)

GulfMix emails each company's members:
- **every Monday**: last week's report (sales against the week before, unusual days, top complaints, reviews to answer)
- **on an unusual day**: an alert when a day in the last 3 days sold far more or less than expected and nothing explains it

Each member turns these on or off in **Account**, and can send themselves last week's report with one button to check.

1. Emails go through Brevo (free, 300 a day): sign up at https://brevo.com, then **SMTP & API → API keys** → create a key
   (it starts with `xkeysib-`). Under **Senders**, add and verify the address you send from.
   In **Security → Authorized IPs**, keep IP blocking off for API keys (Render's address changes).
2. Set `BREVO_API_KEY` and `EMAIL_FROM` in `backend/.env` and in Render (gulfmix-api → Environment).
3. A free Render server sleeps, so a free **GitHub Actions** schedule wakes it every morning at 07:15 Dubai time
   (`.github/workflows/gulfmix-daily.yml`). It needs two repository secrets (GitHub → Settings → Secrets and variables → Actions):
   - `GULFMIX_API_URL` = your API address, e.g. `https://gulfmix-api.onrender.com`
   - `GULFMIX_TASKS_TOKEN` = the `TASKS_TOKEN` value Render generated (gulfmix-api → Environment)
4. Test it: GitHub → **Actions → GulfMix daily emails → Run workflow**. Each email is sent once, however often it runs.

The same morning run also checks each linked Google listing for new reviews (see below).

## Your own Google reviews

In setup (or on the Reviews page), click **Find on Google** next to a branch and pick its listing. GulfMix pulls
its newest reviews, reads them, and checks for new ones every morning (or when you click **Check for new reviews**).
Only reviews it hasn't seen are added, so your history keeps growing. Needs `SERPAPI_KEY` (2 searches per check).
Without it, upload a Google Takeout file or a CSV instead.

## Targets, products and exports

- **Monthly targets** (Insights): set one for the company and/or each branch. The bar shows sales so far, where the
  month is heading (remaining days at the same weekday's recent average) and how much a day is still needed.
- **Products**: if the sales file has an item column (item, product, menu item, service…), with optional quantity,
  GulfMix shows which products make 80% of sales and which are rising or falling over the last 4 weeks.
- **Download Excel** (Insights): daily sales, weekly sales by branch, the forecast, every unusual day, products and reviews.
- **Download PDF** (Weekly report): prints the report cleanly, or saves it as a PDF.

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
| Sentiment | negative / neutral / positive in English, Arabic, Arabizi, mixed | fine-tuned XLM-RoBERTa (ONNX), distilled into a small model for the server | `GulfMix.ipynb`, `GulfMix_Distill.ipynb` |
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

## Checking reviews (GulfMix staff only): real accuracy and better training data

Clients never label anything. You (GulfMix staff) do:
1. Add your sign-in email to `ADMIN_EMAILS` (backend/.env and Render). Sign in with that email.
2. **Account > Label reviews** shows real client reviews nobody has checked (Arabizi and Arabic first; demo and sample
   data left out). Press 1 / 2 / 3 for negative / neutral / positive, S to skip. The model's guess isn't shown, so it
   can't sway you. Staff also see "Right?" under each review on the Reviews page.
3. A check fixes that review everywhere (counts, reports, alerts) and measures the model: the Label page and
   Insights > Models show live accuracy against the **70% target**, next to the keyword rules on the same reviews.
4. **Download every checked review (CSV)**, put it in `gulfmix_data` on Google Drive as `checked_reviews.csv`, and run
   `GulfMix_Distill.ipynb`: it trains on 80%, keeps 20% as the final test, and only uploads a model that reaches 70%
   and beats the keyword rules on those held-out real reviews.

If you use clients' reviews to improve the model, say so in your terms.

## How the models were checked for overfitting

Every model is tested on data it never trained on, and only used when it beats a simple rule.

- **Sales forecast**: tested on simulated UAE businesses (café, salon, shop, new business; summer dip, Ramadan, Eid,
  paydays, promotions, noise) the model never saw, against a simple "last 4 weeks" rule. For each company it's only
  used when it beats the simple method on that company's own last 7–8 weeks (by 10% with under a year of data).
  Two leaks were found and fixed: the test's growth rate now comes only from weeks before the test, and the no-show
  model no longer counts cancelled bookings in "how busy was that day".
- **No-show risk**: AUC on training vs unseen months within 0.00–0.05 on three different datasets, and its
  percentages are honest (predicted vs actual no-show rate within about 3 points in every fifth of bookings). On the
  simulated salon, even a model that knew each client's hidden true chance of not turning up would score only
  0.68–0.75 AUC; GulfMix scores 0.67–0.71, within 0.01–0.04 of that ceiling. Pushing it to 0.8 would mean leaking
  information it can't know when a booking is made, so it isn't done.
- **Unusual days**: tested by planting 192 big drops and spikes in simulated sales, with and without a lasting
  jump in sales (a new menu, a second delivery app). The model now follows lasting changes in level and compares
  with the median of last year's same weekday, and the cutoff is 3.5 robust deviations: it finds about 62% of planted
  days with 25–31 false flags, against 53–67% with 34–66 false flags before. Fewer false alerts matter most,
  because each one can become an email.
- **What complaints cost**: on simulated businesses with no real effect, a topic is wrongly flagged 0–6% of the time
  (several topics are tested at once, so each must pass a stricter, Bonferroni-corrected bar). But with one or two
  reviews a day, a topic's complaint share is mostly chance, so a real cost can't be measured reliably and would be
  underestimated. The model now checks this (how much of the measure is counting noise, and whether complaints
  help predict unseen days) and says "not measurable yet" instead of showing a number it can't stand behind.
- **Sentiment**: the keyword rules (used when no trained model is available) now handle "not" a few words back
  ("ma kan zain" = wasn't good) and read Gulf Arabizi through GulfMix's word list: 65.4% → 71.2% on the 52
  human-written Gulf reviews, without choosing words from those reviews. On the same reviews, the fine-tuned
  XLM-RoBERTa scored about 0.57 macro-F1, lower than the keyword rules (0.69). The Distill notebook therefore also
  tries averaging the small model with the keyword rules (a fixed 50/50, chosen on the other test sets) and only
  ships something that beats the rules on the Gulf reviews.

## Limits

- With under a year of sales, the forecast is only about as good as the simple rule; it gets clearly better with 12+ months.
- The fine-tuned sentiment model was trained mostly on tweets and Tunisian Arabizi, and is weaker on Gulf customer
  reviews than it should be. The best fix is real labelled Gulf reviews: once you have a few hundred from customers,
  label them and fine-tune on them.
- The 52 Gulf test reviews are few, and were written for this project; treat their scores as a rough guide.
- What complaints cost needs a lot of reviews (about 5 a day) before it can show a number.

The Gulf Arabizi test set is still small, spelling varies a lot between people, and sarcasm is hard for any model. Results are estimates; check important reviews yourself.
