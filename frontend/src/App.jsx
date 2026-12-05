import { useEffect, useState } from "react";
import { api, loadPref, savePref } from "./lib/api";
import CheckReview from "./pages/CheckReview";
import Reviews from "./pages/Reviews";
import Report from "./pages/Report";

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

  useEffect(() => { api.health().then(setHealth).catch(() => setHealth(null)); }, []);
  useEffect(() => { savePref("gulfmix.business", business); }, [business]);

  return (
    <div className="min-h-screen">
      <header className="border-b border-line">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-8 gap-y-3 px-5 py-4 sm:px-8">
          <a href="/" className="text-[22px] font-semibold tracking-tight">
            Gulf<span className="mark-arabizi">Mix</span>
          </a>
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
            <label className="hidden items-center gap-2 text-[13px] text-ink-soft md:flex">
              Business
              <input
                value={business}
                onChange={(e) => setBusiness(e.target.value)}
                placeholder="e.g. Karak House"
                className="w-36 rounded-full border border-line bg-card px-3 py-1.5 text-[14px] text-ink focus:border-ink focus:outline-none"
              />
            </label>
            {health !== undefined && <Status health={health} />}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-5 py-12 sm:px-8 sm:py-16">
        {tab === "check" && <CheckReview business={business} />}
        {tab === "reviews" && <Reviews batch={batch} setBatch={setBatch} business={business} goToReport={() => setTab("report")} />}
        {tab === "report" && <Report batch={batch} business={business} goToReviews={() => setTab("reviews")} />}
      </main>

      <footer className="mx-auto max-w-6xl px-5 pb-10 text-[13px] text-ink-soft sm:px-8">
        GulfMix reads English, Arabic and Arabizi reviews. Results are model estimates; check important ones yourself.
      </footer>
    </div>
  );
}
