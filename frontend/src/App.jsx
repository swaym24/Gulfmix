import { useEffect, useState } from "react";
import { api, clearSession, clearWorkspaceKey, getSession, getWorkspaceKey, loadPref, savePref, setSession, setWorkspaceKey } from "./lib/api";
import { hasReviews } from "./lib/company";
import Overview from "./pages/Overview";
import Reviews from "./pages/Reviews";
import Report from "./pages/Report";
import Business from "./pages/Business";
import Insights from "./pages/Insights";
import Bookings from "./pages/Bookings";
import DemoTour from "./components/DemoTour";
import Setup from "./pages/Setup";
import Account from "./pages/Account";
import Label from "./pages/Label";

function Status({ health }) {
  const parts = [];
  if (health && health.model_ready === false) parts.push("Model loading");
  else if (health?.demo_mode) parts.push("Demo model");
  if (health && !health.ai_enabled) parts.push("AI off");
  const text = !health ? "API offline" : parts.length ? parts.join(", ") : "Model and AI ready";
  const color = !health ? "bg-crimson" : parts.length ? "bg-date" : "bg-sea";
  return (
    <span className="flex items-center gap-2 text-[13px] text-ink-soft" title={text}>
      <i className={`h-2 w-2 rounded-full ${color}`} aria-hidden />
      <span className="sr-only">{text}</span>
    </span>
  );
}

export default function App() {
  // links back from Foodics land on ?tab=sales&foodics=connected
  const params = new URLSearchParams(window.location.search);
  const [tab, setTab] = useState(() => ({ sales: "insights", account: "account" }[params.get("tab")] || "overview"));
  const [insightsView, setInsightsView] = useState("sales");
  const [foodicsNotice] = useState(() => params.get("foodics") || "");
  useEffect(() => { if (params.get("tab")) window.history.replaceState(null, "", window.location.pathname); }, []);   // eslint-disable-line react-hooks/exhaustive-deps

  const [health, setHealth] = useState(undefined);
  const [healthTry, setHealthTry] = useState(0);
  const [user, setUser] = useState(null);
  const [role, setRole] = useState(null);
  const [companies, setCompanies] = useState([]);
  const [company, setCompany] = useState(null);
  const [booted, setBooted] = useState(false);
  const [search, setSearch] = useState("");
  const [lookup, setLookup] = useState("");
  const [signInError, setSignInError] = useState("");
  const [theme, setTheme] = useState(() => loadPref("gulfmix.theme", "dark"));
  useEffect(() => { document.documentElement.dataset.theme = theme; savePref("gulfmix.theme", theme); }, [theme]);

  const db = !!health?.database;
  const ai = !!health?.ai_enabled;
  const auto = !!health?.auto_reviews;
  const signInReady = !!health?.google_sign_in;
  const business = company?.name || "";

  function applyMe(me) {
    setUser(me.user); setRole(me.role); setCompanies(me.companies || []); setCompany(me.company);
    if (me.workspace_key) setWorkspaceKey(me.workspace_key); else clearWorkspaceKey();
  }

  // start: who is signed in, and which company this browser is looking at
  useEffect(() => {
    api.health().then(async (h) => {
      setHealth(h);
      if (!h.database) return;
      if (getSession()) {
        try { applyMe(await api.me()); return; } catch { clearSession(); }
      }
      if (getWorkspaceKey()) {
        try { setCompany(await api.company()); } catch { clearWorkspaceKey(); }
      }
    }).catch(() => setHealth(null)).finally(() => setBooted(true));
  }, []);

  // keep checking while the API is unreachable (it may still be starting or waking up) or the model is still loading
  useEffect(() => {
    if (health === undefined || (health && health.model_ready !== false && health.database)) return;
    const t = setTimeout(() => {
      api.health().then((h) => {
        const cameBack = health === null || (!health.database && h.database);
        setHealth(h);
        if (cameBack) window.location.reload();       // it came up: start properly (company, session)
        else if (!h.database) setHealthTry((n) => n + 1);   // keep checking until the database connects
      }).catch(() => { setHealth(null); setHealthTry((n) => n + 1); });
    }, health === null ? 5000 : !health.database ? 15000 : 3000);
    return () => clearTimeout(t);
  }, [health, healthTry]);

  const tabs = [
    { id: "overview", label: "Overview" },
    ...(hasReviews(company) ? [{ id: "reviews", label: "Reviews" }] : []),
    { id: "report", label: "Weekly report" },
    ...(company?.bookings ? [{ id: "bookings", label: "Appointments" }] : []),
    { id: "insights", label: "Insights" },
  ];
  const go = (id, view) => {
    if (id === "sales" || id === "history") { setInsightsView(id === "sales" ? "sales" : "competitors"); id = "insights"; }
    if (id === "insights" && view) setInsightsView(view);
    setTab(id); window.scrollTo(0, 0);
  };
  const [tour, setTour] = useState(() => { const v = loadPref("gulfmix.tour", ""); return v === "" ? null : Number(v); });
  const isDemo = (company?.name || "").startsWith("Demo:") && !user;
  useEffect(() => { savePref("gulfmix.tour", tour === null ? "" : String(tour)); }, [tour]);
  const [demoBusy, setDemoBusy] = useState("");
  async function startDemo() {
    setSignInError("");
    setDemoBusy(health ? "Opening the demo…" : "Waking up the server… (the free server sleeps when nobody uses it; up to a minute)");
    const slow = setTimeout(() => setDemoBusy("Still waking up the free server… almost there"), 15000);
    try {
      const r = await api.demo();
      clearSession(); setUser(null); setRole(null); setCompanies([]);
      setWorkspaceKey(r.workspace_key); setCompany(r.company); setTour(0);
    } catch (e) { setSignInError(e.message); } finally { clearTimeout(slow); setDemoBusy(""); }
  }
  const lookUp = (q) => { setLookup(q); setTab("business"); };

  function signedIn(r) {
    setSession(r.session);
    applyMe(r);
    go(r.company?.setup_done ? "overview" : "setup");
  }
  async function signIn(credential) {
    setSignInError("");
    try { signedIn(await api.googleSignIn(credential)); } catch (e) { setSignInError(e.message); }
  }
  async function signOut() {
    try { await api.logout(); } catch { /* signed out locally anyway */ }
    clearSession(); clearWorkspaceKey();
    setUser(null); setRole(null); setCompanies([]); setCompany(null); go("overview");
  }
  function startOver(to = "") {
    clearSession(); clearWorkspaceKey();
    try { Object.keys(localStorage).filter((k) => k.startsWith("gulfmix.") && k !== "gulfmix.theme").forEach((k) => localStorage.removeItem(k)); } catch { /* ignore */ }
    window.location.assign(window.location.pathname + (to ? `?tab=${to}` : ""));
  }
  async function switchCompany(key) {
    setWorkspaceKey(key);
    try { applyMe(await api.me()); go("overview"); } catch (e) { setSignInError(e.message); }
  }
  async function newCompany() {
    try { applyMe(await api.newCompany()); go("setup"); } catch (e) { setSignInError(e.message); }
  }
  const setupDone = (saved) => { setCompany(saved); setRole((r) => r || null); go("overview"); };

  return (
    <div className="min-h-screen">
      <header className="border-b border-line">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-3 px-5 py-4 sm:px-8">
          <button onClick={() => go("overview")} className="font-display text-[26px] font-bold" aria-label="GulfMix, overview">
            Gulf<span className="mark-arabizi">Mix</span>
          </button>
          <nav aria-label="Main" className="order-3 flex w-full gap-1 overflow-x-auto sm:order-none sm:w-auto">
            {tabs.map((t) => (
              <button key={t.id} onClick={() => go(t.id)} aria-current={tab === t.id ? "page" : undefined}
                className={`whitespace-nowrap rounded-full px-4 py-2 text-[15px] transition-colors ${tab === t.id ? "bg-ink text-paper" : "text-ink-soft hover:text-ink"}`}>
                {t.label}
              </button>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-3">
            <form role="search" onSubmit={(e) => { e.preventDefault(); if (search.trim().length > 1) lookUp(search.trim()); }}
              className="flex items-center rounded-full border border-line bg-card focus-within:border-ink">
              <input id="search" value={search} onChange={(e) => setSearch(e.target.value)} aria-label="Search businesses, types of place and areas"
                title='A name ("Chai Spot"), a type ("burger") or an area ("barsha")'
                placeholder="Search a name, type or area" className="w-36 bg-transparent py-1.5 pl-3 text-[14px] text-ink focus:outline-none xl:w-48" />
              <button type="submit" disabled={search.trim().length < 2} aria-label="Search" title="Search"
                className="m-0.5 grid h-7 w-7 place-items-center rounded-full text-ink-soft hover:bg-ink hover:text-paper disabled:opacity-40 disabled:hover:bg-transparent disabled:hover:text-ink-soft">
                <svg viewBox="0 0 20 20" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden>
                  <circle cx="8.5" cy="8.5" r="5.5" /><path d="m13 13 4.5 4.5" strokeLinecap="round" />
                </svg>
              </button>
            </form>
            {isDemo && (
              <span className="flex items-center gap-2 rounded-full border border-date/60 px-3 py-1 text-[13px]">
                Demo
                {tour === null && <button onClick={() => setTour(0)} className="underline underline-offset-4">Tour</button>}
                <button onClick={() => startOver()} className="underline underline-offset-4">Exit</button>
              </span>
            )}
            {health !== undefined && <Status health={health} />}
            <button onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
              aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"} title={theme === "dark" ? "Light mode" : "Dark mode"}
              className="grid h-8 w-8 place-items-center rounded-full border border-line text-ink-soft hover:border-ink hover:text-ink">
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
            <button onClick={() => go("account")} aria-current={tab === "account" ? "page" : undefined}
              className={`rounded-full px-3 py-1.5 text-[14px] ${user ? "border border-line" : "bg-ink text-paper"} ${tab === "account" ? "border-ink" : ""}`}
              title={user ? `${user.email}` : "Sign in"}>
              {user ? (user.name ? user.name.split(" ")[0] : user.email.split("@")[0]).slice(0, 18) : "Sign in"}
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-5 py-12 sm:px-8 sm:py-16">
        {signInError && <p role="alert" className="mb-6 rounded-lg border border-crimson/30 bg-crimson/5 px-4 py-3 text-[15px] text-crimson">{signInError}</p>}
        {!booted ? <p className="text-[17px] text-ink-soft">Loading…</p> : (
          <>
            {tab === "overview" && <Overview company={company} dbAvailable={db} dbError={health?.database_error} apiDown={health === null} autoReviews={auto} aiEnabled={ai} signInReady={signInReady}
              user={user} go={go} onStartSetup={() => go("setup")} onDemo={startDemo} demoBusy={demoBusy} />}
            {tab === "setup" && <Setup company={company} signedIn={!!user} isOwner={!user || role === "owner"} autoReviews={auto}
              signInReady={signInReady} onSignIn={signIn} onSignedIn={signedIn} theme={theme} foodicsAvailable={!!health?.foodics}
              onDemo={startDemo} demoBusy={demoBusy}
              onDone={setupDone} editing={!!company?.setup_done} />}
            {tab === "reviews" && <Reviews company={company} dbAvailable={db} autoReviews={auto} aiEnabled={ai} go={go} lookUp={lookUp} onCompanyChange={setCompany} isAdmin={!!user?.is_admin} />}
            {tab === "label" && <Label user={user} go={go} />}
            {tab === "bookings" && <Bookings company={company} dbAvailable={db} />}
            {tab === "report" && <Report company={company} dbAvailable={db} aiEnabled={ai} go={go} />}
            {tab === "insights" && <Insights key={insightsView} view={insightsView} setView={setInsightsView} dbAvailable={db} company={company}
              business={business} autoReviews={auto} aiEnabled={ai} foodicsNotice={foodicsNotice} openBusiness={lookUp} onCompanyChange={setCompany} health={health} isAdmin={!!user?.is_admin} />}
            {tab === "business" && <Business query={lookup} dbAvailable={db} autoReviews={auto} business={business} aiEnabled={ai} />}
            {tab === "account" && <Account user={user} role={role} companies={companies} company={company} theme={theme}
              signInReady={signInReady} onSignIn={signIn} onSignedIn={signedIn} onSignOut={signOut} onStartOver={startOver} onDemo={startDemo} demoBusy={demoBusy} onCompanyChange={setCompany} onSwitch={switchCompany}
              onEditCompany={() => go("setup")} onNewCompany={newCompany} onKeyChange={(k) => setWorkspaceKey(k)} go={go} />}
          </>
        )}
      </main>

      {isDemo && tour !== null && <DemoTour step={tour} setStep={setTour} go={go} onEnd={() => setTour(null)}
        onSignIn={() => startOver("account")} />}

      <footer className="mx-auto max-w-6xl px-5 pb-10 text-[13px] text-ink-soft sm:px-8">
        GulfMix reads English, Arabic and Arabizi reviews. Results are model estimates; check important ones yourself.
      </footer>
    </div>
  );
}
