import { useEffect, useState } from "react";
import { api, loadPref, savePref } from "./lib/api";
import CheckReview from "./pages/CheckReview";
import Reviews from "./pages/Reviews";
import Report from "./pages/Report";
import Business from "./pages/Business";

const TABS = [
  { id: "check", label: "Check a review" },
  { id: "reviews", label: "All reviews" },
  { id: "report", label: "Weekly report" },
];

function Status({ health }) {
  if (!health) return <span className="text-[13px] text-crimson">API offline</span>;
  const parts = [];
  if (health.demo_mode) parts.push("Demo model");
  if (!health.ai_enabled) parts.push("AI off");
  if (!parts.length) return <span className="text-[13px] text-sea">Model and AI ready</span>;
  return <span className="text-[13px] text-ink-soft" title="Set MODEL_ID and LLM_API_KEY in backend/.env">{parts.join(", ")}</span>;
}

export default function App() {
  const [tab, setTab] = useState("check");
  const [batch, setBatch] = useState(null);
  const [health, setHealth] = useState(undefined);
  const [business, setBusiness] = useState(() => loadPref("gulfmix.business"));
  const [lookup, setLookup] = useState("");          // business name searched from the header
  const [pasteTick, setPasteTick] = useState(0);     // opens the paste box on All reviews

  useEffect(() => { api.health().then(setHealth).catch(() => setHealth(null)); }, []);
  useEffect(() => { savePref("gulfmix.business", business); }, [business]);

  return (
    <div className="min-h-screen">
      <header className="border-b border-line">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-8 gap-y-3 px-5 py-4 sm:px-8">
          <button onClick={() => setTab("check")} className="font-display text-[26px] font-bold" aria-label="GulfMix, check a review">
            Gulf<span className="mark-arabizi">Mix</span>
          </button>
          <nav aria-label="Main" className="order-3 flex w-full gap-1 overflow-x-auto sm:order-none sm:w-auto">
            {TABS.map((t) => (
              <button
                key={t.id}
                onClick={() => setTab(t.id)}
                aria-current={tab === t.id ? "page" : undefined}
                className={`whitespace-nowrap rounded-full px-4 py-2 text-[15px] transition-colors ${tab === t.id ? "bg-ink text-paper" : "text-ink-soft hover:text-ink"}`}
              >
                {t.label}
              </button>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-4">
            <form
              role="search"
              onSubmit={(e) => {
                e.preventDefault();
                if (!business.trim()) return;
                setLookup(business.trim());
                setTab("business");
              }}
              className="flex items-center gap-2"
            >
              <label htmlFor="business" className="text-[13px] text-ink-soft">Business</label>
              <div className="flex items-center rounded-full border border-line bg-card focus-within:border-ink">
                <input
                  id="business"
                  title="Your business name, used in replies and reports. Search shows its details and reviews."
                  value={business}
                  onChange={(e) => setBusiness(e.target.value)}
                  placeholder="e.g. Chai Spot"
                  className="w-36 bg-transparent py-1.5 pl-3 text-[14px] text-ink focus:outline-none sm:w-44"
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
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-5 py-12 sm:px-8 sm:py-16">
        {tab === "check" && <CheckReview business={business} aiEnabled={!!health?.ai_enabled} />}
        {tab === "business" && <Business query={lookup} analyseReviews={() => { setPasteTick((n) => n + 1); setTab("reviews"); }} />}
        {tab === "reviews" && <Reviews pasteTick={pasteTick} batch={batch} setBatch={setBatch} business={business} aiEnabled={!!health?.ai_enabled} dbAvailable={!!health?.database} goToReport={() => setTab("report")} />}
        {tab === "report" && <Report batch={batch} business={business} goToReviews={() => setTab("reviews")} />}
      </main>

      <footer className="mx-auto max-w-6xl px-5 pb-10 text-[13px] text-ink-soft sm:px-8">
        GulfMix reads English, Arabic and Arabizi reviews. Results are model estimates; check important ones yourself.
      </footer>
    </div>
  );
}
