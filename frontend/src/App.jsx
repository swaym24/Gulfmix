import { useEffect, useState } from "react";
import { api, loadPref, savePref } from "./lib/api";
import CheckReview from "./pages/CheckReview";
import Reviews from "./pages/Reviews";
import Report from "./pages/Report";
import Business from "./pages/Business";
import History from "./pages/History";
import Sales from "./pages/Sales";

const TABS = [
  { id: "check", label: "Check a review" },
  { id: "reviews", label: "All reviews" },
  { id: "report", label: "Weekly report" },
  { id: "history", label: "History" },
  { id: "sales", label: "Sales" },
];

function Status({ health }) {
  const parts = [];
  if (health?.demo_mode) parts.push("Demo model");
  if (health && !health.ai_enabled) parts.push("AI off");
  const text = !health ? "API offline" : parts.length ? parts.join(", ") : "Model and AI ready";
  const color = !health ? "bg-crimson" : parts.length ? "bg-date" : "bg-sea";
  return (
    <span className="flex items-center gap-2 text-[13px] text-ink-soft" title={text}>
      <i className={`h-2 w-2 rounded-full ${color}`} aria-hidden />
      <span className="sr-only xl:not-sr-only">{text}</span>
    </span>
  );
}

export default function App() {
  // links back from Foodics land on ?tab=sales&foodics=connected
  const params = new URLSearchParams(window.location.search);
  const [tab, setTab] = useState(() => (params.get("tab") === "sales" ? "sales" : "check"));
  const [foodicsNotice] = useState(() => params.get("foodics") || "");
  useEffect(() => { if (params.get("tab")) window.history.replaceState(null, "", window.location.pathname); }, []);   // eslint-disable-line react-hooks/exhaustive-deps
  const [batch, setBatch] = useState(null);
  const [health, setHealth] = useState(undefined);
  const [business, setBusiness] = useState(() => loadPref("gulfmix.business"));
  const [lookup, setLookup] = useState("");          // business name searched from the header
  const [openPaste, setOpenPaste] = useState(false); // open the paste box once, when coming from the Business page
  const [reviewsFor, setReviewsFor] = useState("");   // "" = my business, or the competitor these reviews belong to
  const [theme, setTheme] = useState(() => loadPref("gulfmix.theme", "dark"));
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    savePref("gulfmix.theme", theme);
  }, [theme]);
  const go = (id) => { setOpenPaste(false); setReviewsFor(""); setTab(id); };
  const lookUp = (name) => { setLookup(name); setTab("business"); };

  useEffect(() => { api.health().then(setHealth).catch(() => setHealth(null)); }, []);
  useEffect(() => { savePref("gulfmix.business", business); }, [business]);

  return (
    <div className="min-h-screen">
      <header className="border-b border-line">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-3 px-5 py-4 sm:px-8">
          <button onClick={() => go("check")} className="font-display text-[26px] font-bold" aria-label="GulfMix, check a review">
            Gulf<span className="mark-arabizi">Mix</span>
          </button>
          <nav aria-label="Main" className="order-3 flex w-full gap-1 overflow-x-auto sm:order-none sm:w-auto">
            {TABS.map((t) => (
              <button
                key={t.id}
                onClick={() => go(t.id)}
                aria-current={tab === t.id ? "page" : undefined}
                className={`whitespace-nowrap rounded-full px-4 py-2 text-[15px] transition-colors ${tab === t.id ? "bg-ink text-paper" : "text-ink-soft hover:text-ink"}`}
              >
                {t.label}
              </button>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-3">
            <form
              role="search"
              onSubmit={(e) => {
                e.preventDefault();
                if (!business.trim()) return;
                lookUp(business.trim());
              }}
              className="flex items-center gap-2"
            >
              <label htmlFor="business" className="sr-only text-[13px] text-ink-soft xl:not-sr-only">Business</label>
              <div className="flex items-center rounded-full border border-line bg-card focus-within:border-ink">
                <input
                  id="business"
                  title="Your business name, used in replies and reports. Search shows its details and reviews."
                  value={business}
                  onChange={(e) => setBusiness(e.target.value)}
                  placeholder="e.g. Chai Spot"
                  className="w-32 bg-transparent py-1.5 pl-3 text-[14px] text-ink focus:outline-none sm:w-40"
                />
                <button
                  type="submit"
                  disabled={!business.trim()}
                  aria-label={`Look up ${business || "this business"}`}
                  title="Look up this business"
                  className="m-0.5 grid h-7 w-7 place-items-center rounded-full text-ink-soft hover:bg-ink hover:text-paper disabled:opacity-40 disabled:hover:bg-transparent disabled:hover:text-ink-soft"
                >
                  <svg viewBox="0 0 20 20" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden>
                    <circle cx="8.5" cy="8.5" r="5.5" /><path d="m13 13 4.5 4.5" strokeLinecap="round" />
                  </svg>
                </button>
              </div>
            </form>
            {health !== undefined && <Status health={health} />}
            <button
              onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
              aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
              title={theme === "dark" ? "Light mode" : "Dark mode"}
              className="grid h-8 w-8 place-items-center rounded-full border border-line text-ink-soft hover:border-ink hover:text-ink"
            >
              {theme === "dark" ? (
                <svg viewBox="0 0 20 20" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden>
                  <circle cx="10" cy="10" r="3.5" /><path d="M10 2v2M10 16v2M2 10h2M16 10h2M4.3 4.3l1.4 1.4M14.3 14.3l1.4 1.4M4.3 15.7l1.4-1.4M14.3 5.7l1.4-1.4" />
                </svg>
              ) : (
                <svg viewBox="0 0 20 20" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" aria-hidden>
                  <path d="M16.5 12.5A7 7 0 0 1 7.5 3.5a7 7 0 1 0 9 9Z" />
                </svg>
              )}
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-5 py-12 sm:px-8 sm:py-16">
        {tab === "check" && <CheckReview business={business} aiEnabled={!!health?.ai_enabled} />}
        {tab === "business" && <Business query={lookup} dbAvailable={!!health?.database} autoReviews={!!health?.auto_reviews}
          business={business} aiEnabled={!!health?.ai_enabled} />}
        {tab === "sales" && <Sales dbAvailable={!!health?.database} business={business} autoReviews={!!health?.auto_reviews}
          aiEnabled={!!health?.ai_enabled} foodicsNotice={foodicsNotice} />}
        {tab === "history" && <History dbAvailable={!!health?.database} autoReviews={!!health?.auto_reviews} openBusiness={lookUp}
          business={business} aiEnabled={!!health?.ai_enabled} />}
        {tab === "reviews" && <Reviews openPaste={openPaste} reviewsFor={reviewsFor} clearReviewsFor={() => setReviewsFor("")} batch={batch} setBatch={setBatch} business={business} aiEnabled={!!health?.ai_enabled} dbAvailable={!!health?.database} goToReport={() => setTab("report")} />}
        {tab === "report" && <Report batch={batch} business={business} goToReviews={() => setTab("reviews")} />}
      </main>

      <footer className="mx-auto max-w-6xl px-5 pb-10 text-[13px] text-ink-soft sm:px-8">
        GulfMix reads English, Arabic and Arabizi reviews. Results are model estimates; check important ones yourself.
      </footer>
    </div>
  );
}
