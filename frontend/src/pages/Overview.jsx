import { useEffect, useMemo, useState } from "react";
import ShowInEnglish from "../components/ShowInEnglish";
import { api, getWorkspaceKey, loadPref } from "../lib/api";
import { hasReviews, typeLabel } from "../lib/company";
import { SENTIMENT_STYLE } from "../lib/samples";
import { Button, ErrorNote } from "../components/ui";
import InstantAnalysis from "../components/InstantAnalysis";
import ReplyBox from "../components/ReplyBox";
import SalesChart from "../components/SalesChart";

const daysAgo = (n) => new Date(Date.now() - n * 86400000).toISOString().slice(0, 10);
const negShare = (rows) => (rows.length ? Math.round((rows.filter((r) => r.sentiment === "negative").length / rows.length) * 100) : null);

/** Your company at a glance. New companies see what to set up first. */
export default function Overview({ company, dbAvailable, dbError, apiDown, autoReviews, aiEnabled, signInReady, user, go, onStartSetup, onDemo, demoBusy }) {
  const [reviews, setReviews] = useState(null);
  const [sales, setSales] = useState(null);
  const [error, setError] = useState("");
  const [fetching, setFetching] = useState(false);
  const currency = loadPref("gulfmix.currency", company?.currency || "AED");
  const withReviews = hasReviews(company);

  const load = () => {
    if (!getWorkspaceKey()) { setReviews({ total: 0, rows: [] }); setSales({ has_sales: false }); return; }
    if (withReviews) api.myReviews().then(setReviews).catch((e) => setError(e.message)); else setReviews({ total: 0, rows: [] });
    api.salesDashboard(currency).then(setSales).catch((e) => setError(e.message));
  };
  useEffect(() => { if (dbAvailable && company?.setup_done) load(); }, [dbAvailable, company?.setup_done]);   // eslint-disable-line react-hooks/exhaustive-deps

  // first visit after setup: get the company's own Google reviews without anyone pressing a button
  useEffect(() => {
    if (!reviews || reviews.total || !withReviews || !autoReviews || !company?.review_sources?.includes("google")) return;
    const flag = `gulfmix.autofetch.${getWorkspaceKey()}`;
    try { if (sessionStorage.getItem(flag)) return; sessionStorage.setItem(flag, "1"); } catch { /* ignore */ }
    setFetching(true);
  }, [reviews]);   // eslint-disable-line react-hooks/exhaustive-deps

  const stats = useMemo(() => {
    const rows = reviews?.rows || [];
    const last = rows.filter((r) => r.date && r.date >= daysAgo(30));
    const prev = rows.filter((r) => r.date && r.date < daysAgo(30) && r.date >= daysAgo(60));
    const pool = last.length ? last : rows;
    const topics = {};
    pool.filter((r) => r.sentiment === "negative").forEach((r) => { topics[r.topic] = (topics[r.topic] || 0) + 1; });
    const main = Object.entries(topics).sort((a, b) => b[1] - a[1])[0];
    const waiting = rows.filter((r) => r.sentiment === "negative" && r.replied === false)
      .sort((a, b) => (b.date || "").localeCompare(a.date || "") || b.confidence - a.confidence);
    return { last, prev, lastNeg: negShare(last), prevNeg: negShare(prev), main, waiting };
  }, [reviews]);

  const money = (v) => new Intl.NumberFormat(currency === "INR" ? "en-IN" : "en-AE", { style: "currency", currency, maximumFractionDigits: 0 }).format(v || 0);
  const compact = (v) => new Intl.NumberFormat(currency === "INR" ? "en-IN" : "en-AE", { style: "currency", currency, notation: "compact", maximumFractionDigits: 1 }).format(v || 0);

  if (!dbAvailable) {
    return (
      <div className="max-w-[70ch] text-[17px] text-ink-soft">
        <p>{apiDown ? "GulfMix can't reach its server right now, so it can't show your company yet."
          : "GulfMix's server is running but can't reach its database, so it can't show your company yet."}</p>
        {apiDown && <p className="mt-2 text-[15px]">If it doesn't come back within a minute: on your laptop, start the backend (backend/start.sh); on the live site, the free server may be waking up.</p>}
        {dbError && <p className="mt-2 text-ink">Reason: {dbError}.</p>}
        <p className="mt-2 text-[15px]">It tries again by itself every few seconds; this page updates when it connects.</p>
      </div>
    );
  }

  // a new visitor or a company that hasn't finished setup
  if (!company?.setup_done) {
    return (
      <div className="max-w-3xl">
        <h1 className="text-[44px] font-semibold leading-[1.02] sm:text-[56px]">Know what your customers say, and what it does to sales.</h1>
        <p className="mt-4 max-w-[60ch] text-[18px] text-ink-soft">
          GulfMix reads your reviews in English, Arabic and Arabizi, puts them next to your sales and tells you where to act first.
        </p>
        <div className="mt-8 flex flex-wrap items-center gap-3">
          <Button onClick={onStartSetup}>Set up my company</Button>
          {!user && <Button variant="quiet" onClick={onDemo} disabled={demoBusy}>{demoBusy || "Try the demo"}</Button>}
        </div>
        <p className="mt-4 text-[14px] text-ink-soft">
          {user ? "Setup takes about two minutes." : "Setup starts with signing in and takes about two minutes. The demo needs no account: a café and salon with sample sales, reviews and bookings, and a short guided tour."}
        </p>
      </div>
    );
  }

  const k = sales?.kpis;
  return (
    <div>
      <section>
        <h1 className="text-[44px] font-semibold leading-[1.02] sm:text-[56px]">{company.name}</h1>
        <p className="mt-2 text-[16px] text-ink-soft">
          {[typeLabel(company.business_type), company.branches?.map((b) => b.name).join(", ")].filter(Boolean).join(": ")}
        </p>
      </section>
      <ErrorNote>{error}</ErrorNote>

      {fetching && (
        <section className="mt-8 space-y-4">
          <p className="text-[16px]">Getting your Google reviews for the first time…</p>
          {(company.branches?.length ? company.branches : [{ name: "", area: "" }]).map((b) => (
            <InstantAnalysis key={b.name || "main"} name={`${company.name} ${b.name}`.trim()} address={b.area} branch={b.name}
              mine autoReviews={autoReviews} dbAvailable={dbAvailable} business={company.name} aiEnabled={aiEnabled}
              onSaved={load} />
          ))}
        </section>
      )}

      <dl className="mt-8 grid gap-x-8 gap-y-6 border-y border-line py-6 sm:grid-cols-2 lg:grid-cols-4">
        {withReviews && (
          <>
            <div>
              <dt className="text-[14px] text-ink-soft">Negative reviews, last 30 days</dt>
              <dd className="mt-1 font-display text-[34px] font-semibold leading-none">{stats.lastNeg == null ? "—" : `${stats.lastNeg}%`}</dd>
              <p className="mt-1 text-[13px] text-ink-soft">
                {stats.last.length} reviews{stats.prevNeg != null && stats.lastNeg != null ? `, ${stats.lastNeg - stats.prevNeg > 0 ? "+" : ""}${stats.lastNeg - stats.prevNeg} pts on the month before` : ""}
              </p>
            </div>
            <div>
              <dt className="text-[14px] text-ink-soft">Waiting for a reply</dt>
              <dd className={`mt-1 font-display text-[34px] font-semibold leading-none ${stats.waiting.length ? "text-crimson" : ""}`}>{reviews ? stats.waiting.length : "—"}</dd>
              <p className="mt-1 text-[13px] text-ink-soft">Unhappy reviews with no reply yet</p>
            </div>
            <div>
              <dt className="text-[14px] text-ink-soft">Main complaint {stats.last.length ? "this month" : ""}</dt>
              <dd className="mt-1 font-display text-[34px] font-semibold capitalize leading-none">{stats.main ? stats.main[0] : "—"}</dd>
              <p className="mt-1 text-[13px] text-ink-soft">{stats.main ? `${stats.main[1]} negative reviews` : "No complaints found"}</p>
            </div>
          </>
        )}
        <div>
          <dt className="text-[14px] text-ink-soft">Sales, last 4 weeks</dt>
          <dd className="mt-1 font-display text-[34px] font-semibold leading-none">{k ? compact(k.last_4_weeks) : "—"}</dd>
          <p className={`mt-1 text-[13px] ${k?.change_4_weeks > 0 ? "text-sea" : k?.change_4_weeks < 0 ? "text-crimson" : "text-ink-soft"}`}>
            {!sales?.has_sales ? <button onClick={() => go("sales")} className="underline underline-offset-4">Add your sales</button>
              : k.change_4_weeks == null ? "Need 8 weeks to compare" : `${k.change_4_weeks > 0 ? "+" : ""}${k.change_4_weeks}% on the 4 weeks before`}
          </p>
        </div>
        {!withReviews && sales?.forecast?.available && (
          <div>
            <dt className="text-[14px] text-ink-soft">Next 12 months (estimate)</dt>
            <dd className="mt-1 font-display text-[34px] font-semibold leading-none">{compact(sales.forecast.next_12_months.expected)}</dd>
            <p className="mt-1 text-[13px] text-ink-soft">Likely {compact(sales.forecast.next_12_months.low)} to {compact(sales.forecast.next_12_months.high)}</p>
          </div>
        )}
      </dl>

      {withReviews && stats.waiting.length > 0 && (
        <section aria-labelledby="waiting-title" className="mt-12">
          <div className="flex flex-wrap items-baseline justify-between gap-3">
            <h2 id="waiting-title" className="text-[26px] font-semibold">Reply to these first</h2>
            <button onClick={() => go("reviews")} className="text-[15px] text-ink-soft underline underline-offset-4 hover:text-ink">
              See all {stats.waiting.length} waiting
            </button>
          </div>
          <ul className="mt-4 divide-y divide-line border-y border-line">
            {stats.waiting.slice(0, 3).map((r) => (
              <li key={r.id} className="grid gap-4 py-5 md:grid-cols-2">
                <div>
                  <p dir="auto" className="text-[17px] leading-relaxed">{r.text}</p>
                  <ShowInEnglish text={r.text} style={r.style} />
                  <p className="mt-1 text-[13px] text-ink-soft">
                    <span className={SENTIMENT_STYLE[r.sentiment].text}>{SENTIMENT_STYLE[r.sentiment].label}</span>
                    <span className="capitalize">, {r.topic}</span>{r.branch ? `, ${r.branch}` : ""}{r.date ? `, ${new Date(r.date + "T00:00:00").toLocaleDateString(undefined, { day: "numeric", month: "short" })}` : ""}
                  </p>
                </div>
                <ReplyBox review={r} business={company.name} compact />
              </li>
            ))}
          </ul>
        </section>
      )}

      {sales?.has_sales && (
        <section aria-labelledby="ov-sales-title" className="mt-12">
          <div className="flex flex-wrap items-baseline justify-between gap-3">
            <h2 id="ov-sales-title" className="text-[26px] font-semibold">{withReviews ? "Sales and complaints" : "Sales"}</h2>
            <button onClick={() => go("sales")} className="text-[15px] text-ink-soft underline underline-offset-4 hover:text-ink">Open your sales</button>
          </div>
          <div className="mt-4"><SalesChart series={sales.series.slice(-26)} forecast={[]} money={money} compact={compact} /></div>
          {sales.insights.length > 0 && (
            <ul className="mt-6 max-w-3xl space-y-3">
              {sales.insights.slice(0, 3).map((i, n) => <li key={n} className="border-l-2 border-sea/60 pl-4 text-[16px] leading-relaxed">{i.text}</li>)}
            </ul>
          )}
        </section>
      )}

      {(!sales?.has_sales || (withReviews && reviews && !reviews.total && !fetching)) && (
        <section aria-labelledby="next-title" className="mt-12 max-w-3xl">
          <h2 id="next-title" className="text-[26px] font-semibold">Next steps</h2>
          <ul className="mt-4 space-y-3">
            {withReviews && reviews && !reviews.total && !fetching && (
              <li className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-card px-5 py-4">
                <span className="text-[16px]">Bring in your reviews</span>
                <span className="flex gap-2">
                  {autoReviews && <Button className="!px-4 !py-1.5 text-[14px]" onClick={() => setFetching(true)}>Get my Google reviews</Button>}
                  <Button variant="quiet" className="!px-4 !py-1.5 text-[14px]" onClick={() => go("reviews")}>Upload reviews</Button>
                </span>
              </li>
            )}
            {!sales?.has_sales && (
              <li className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-card px-5 py-4">
                <span className="text-[16px]">Add your sales to see revenue, forecasts and which branch needs attention</span>
                <Button className="!px-4 !py-1.5 text-[14px]" onClick={() => go("sales")}>Add sales</Button>
              </li>
            )}
          </ul>
        </section>
      )}
    </div>
  );
}
