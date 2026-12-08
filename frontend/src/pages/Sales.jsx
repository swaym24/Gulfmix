import { useEffect, useRef, useState } from "react";
import AiText from "../components/AiText";
import { api, ensureWorkspace, getWorkspaceKey, loadPref, savePref } from "../lib/api";
import { Button, ErrorNote } from "../components/ui";
import SalesChart from "../components/SalesChart";
import InstantAnalysis from "../components/InstantAnalysis";
import AskSales from "../components/AskSales";
import ManualSales from "../components/ManualSales";
import MLInsights from "../components/MLInsights";
import Targets from "../components/Targets";
import Products from "../components/Products";

const CURRENCIES = ["AED", "USD", "INR"];
const STATUS = {
  act: { label: "Act first", cls: "bg-crimson/15 text-crimson" },
  watch: { label: "Watch", cls: "bg-date/25 text-ink" },
  ok: { label: "Doing well", cls: "bg-sea/15 text-sea" },
};

function downloadTemplate() {
  const csv = "﻿date,branch,sales,orders,channel\n2026-12-01,JLT,4200,52,dine-in\n2026-12-01,JLT,2600,41,delivery\n2026-12-01,Dubai Marina,5100,60,dine-in\n";
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
  Object.assign(document.createElement("a"), { href: url, download: "gulfmix-sales-template.csv" }).click();
  URL.revokeObjectURL(url);
}

const signed = (v, unit = "%") => (v == null ? "—" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v)}${unit}`);

export default function Sales({ dbAvailable, company, business, autoReviews, aiEnabled, foodicsNotice }) {
  const [currency, setCurrency] = useState(() => loadPref("gulfmix.currency", "AED"));
  const [fileCurrency, setFileCurrency] = useState("AED");
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [explain, setExplain] = useState("");
  const [branchReviews, setBranchReviews] = useState(null);
  const [typing, setTyping] = useState(false);
  const fileRef = useRef(null);
  const synced = useRef(false);

  const locale = currency === "INR" ? "en-IN" : "en-AE";
  const money = (v) => new Intl.NumberFormat(locale, { style: "currency", currency, maximumFractionDigits: 0 }).format(v || 0);
  const compact = (v) => new Intl.NumberFormat(locale, { style: "currency", currency, notation: "compact", maximumFractionDigits: 1 }).format(v || 0);

  async function load(cur = currency) {
    if (!getWorkspaceKey()) { setData({ has_sales: false }); return; }
    try {
      const d = await api.salesDashboard(cur);
      setData(d);
      // keep connected sales fresh without anyone pressing a button
      const last = d.foodics?.last_sync ? new Date(d.foodics.last_sync) : null;
      if (d.foodics?.connected && !synced.current && (!last || Date.now() - last > 12 * 3600 * 1000)) {
        synced.current = true;
        api.foodicsSync().then(() => setNote("Getting your latest sales from Foodics. This page updates in a minute.")).catch(() => {});
        setTimeout(() => load(cur), 60000);
      }
    } catch (e) { setError(e.message); }
  }
  useEffect(() => { if (dbAvailable) load(); }, [dbAvailable]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (foodicsNotice === "connected") setNote("Foodics is connected. Your sales are syncing now, which can take a few minutes the first time.");
    if (foodicsNotice === "failed") setError("Foodics didn't connect. Try again, or upload a sales file instead.");
  }, [foodicsNotice]);

  function pickCurrency(c) { setCurrency(c); savePref("gulfmix.currency", c); setExplain(""); load(c); }

  async function run(label, fn) {
    setBusy(label); setError(""); setNote("");
    try { await ensureWorkspace(business); await fn(); await load(); } catch (e) { setError(e.message); } finally { setBusy(""); }
  }
  const upload = (file) => file && run("upload", async () => {
    const r = await api.salesUpload(file, fileCurrency);
    setNote(`Saved ${r.saved} days of sales (${r.first_day} to ${r.last_day})${r.products ? `, with ${r.products} products` : ""}${r.skipped ? `. Skipped ${r.skipped} rows without a date or amount` : ""}.`);
  });
  const sample = () => run("sample", () => api.salesSample());
  const clear = () => window.confirm("Remove all sales from GulfMix? Your reviews stay.") && run("clear", () => api.salesClear());
  async function connectFoodics() {
    setError("");
    try { await ensureWorkspace(business); const { url } = await api.foodicsConnect(); window.location.href = url; }
    catch (e) { setError(e.message); }
  }
  async function askAI() {
    setBusy("ai"); setError("");
    try { setExplain((await api.salesExplain(currency)).text); } catch (e) { setError(e.message); } finally { setBusy(""); }
  }

  if (!dbAvailable) {
    return (
      <section className="max-w-3xl">
        <h1 className="text-[40px] font-semibold leading-[1.02] sm:text-[52px]">Sales and reviews</h1>
        <p className="mt-3 text-[17px] text-ink-soft">This needs the database. Check that the backend is running and DATABASE_URL is set.</p>
      </section>
    );
  }
  if (!data) return <p className="text-[17px] text-ink-soft">Loading your sales…</p>;

  const k = data.kpis, f = data.forecast;
  const fileInput = (
    <input ref={fileRef} type="file" accept=".csv,text/csv" className="sr-only"
      onChange={(e) => { upload(e.target.files[0]); e.target.value = ""; }} />
  );
  const currencyPicker = (
    <div role="group" aria-label="Show money in" className="flex rounded-full border border-line p-0.5">
      {CURRENCIES.map((c) => (
        <button key={c} onClick={() => pickCurrency(c)} aria-pressed={currency === c}
          className={`rounded-full px-3.5 py-1 text-[14px] ${currency === c ? "bg-ink text-paper" : "text-ink-soft hover:text-ink"}`}>{c}</button>
      ))}
    </div>
  );

  if (!data.has_sales) {
    return (
      <div>
        <section className="max-w-3xl">
          <h1 className="text-[40px] font-semibold leading-[1.02] sm:text-[52px]">See how reviews and sales move together.</h1>
          <p className="mt-3 max-w-[62ch] text-[17px] text-ink-soft">
            Connect your sales once. GulfMix puts them next to your reviews, shows which branch needs attention and estimates the next two years.
          </p>
        </section>
        <ErrorNote>{error}</ErrorNote>
        {note && <p className="mt-4 text-[15px] text-sea">{note}</p>}
        <div className="mt-8 grid gap-4 lg:grid-cols-2">
          <section className="flex flex-col rounded-2xl border border-line bg-card p-6">
            <h2 className="text-[22px] font-semibold">Connect Foodics</h2>
            <p className="mt-1 text-[15px] text-ink-soft">Sign in to Foodics once and your daily sales update by themselves, for every branch.</p>
            <div className="mt-auto pt-6">
              {data.foodics?.available
                ? <Button onClick={connectFoodics}>Connect Foodics</Button>
                : <p className="text-[14px] text-ink-soft">Coming soon. Upload a sales file in the meantime.</p>}
            </div>
          </section>
          <section className="flex flex-col rounded-2xl border border-line bg-card p-6">
            <h2 className="text-[22px] font-semibold">Upload a sales file</h2>
            <p className="mt-1 text-[15px] text-ink-soft">
              Any POS export works: daily totals or a list of orders. It needs a date and a sales column; branch, orders and channel are optional.
            </p>
            <div className="mt-auto flex flex-wrap items-center gap-2 pt-6">
              {fileInput}
              <Button onClick={() => fileRef.current?.click()} disabled={!!busy}>{busy === "upload" ? "Reading your sales…" : "Choose CSV file"}</Button>
              <label className="flex items-center gap-2 text-[14px] text-ink-soft">
                in
                <select value={fileCurrency} onChange={(e) => setFileCurrency(e.target.value)}
                  className="rounded-full border border-line bg-paper px-3 py-1.5 text-ink">
                  {CURRENCIES.map((c) => <option key={c}>{c}</option>)}
                </select>
              </label>
              <Button variant="quiet" onClick={downloadTemplate}>Download template</Button>
            </div>
          </section>
        </div>
        <div className="mt-4"><ManualSales company={company} onSaved={() => load()} /></div>
        <p className="mt-5 text-[15px] text-ink-soft">
          Just looking?{" "}
          <button onClick={sample} disabled={!!busy} className="underline underline-offset-4 hover:text-ink">
            {busy === "sample" ? "Creating sample data…" : "Try it with sample data for a two-branch café"}
          </button>
        </p>
      </div>
    );
  }

  const conf = { good: "Good confidence", medium: "Medium confidence", low: "Low confidence" }[f?.confidence] || "";

  return (
    <div>
      <section className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-[40px] font-semibold leading-[1.02] sm:text-[52px]">Sales and reviews</h1>
          <p className="mt-2 text-[15px] text-ink-soft">
            {new Date(k.first_day).toLocaleDateString(undefined, { month: "short", year: "numeric" })} to{" "}
            {new Date(k.last_day).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })}
            {data.branches.length ? `, ${data.branches.length} branch${data.branches.length > 1 ? "es" : ""}` : ""}
            {data.foodics?.connected ? `, synced from Foodics${data.foodics.last_sync ? ` ${new Date(data.foodics.last_sync).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}` : ""}` : ""}
          </p>
        </div>
        {currencyPicker}
      </section>

      {data.sources?.includes("manual") && (
        <section aria-label="Add a day's sales" className="mt-6 rounded-2xl border border-line bg-card px-6 py-4">
          <h2 className="text-[18px] font-semibold">Add a day's sales</h2>
          <ManualSales company={company} compact onSaved={() => load()} />
        </section>
      )}
      {data.sample && (
        <p className="mt-5 rounded-xl border border-date/50 bg-date/10 px-4 py-3 text-[15px]">
          This is sample data for a made-up two-branch café, so you can see how it works.{" "}
          <button onClick={clear} className="underline underline-offset-4">Remove sample data</button>
        </p>
      )}
      <ErrorNote>{error}</ErrorNote>
      {note && <p className="mt-4 text-[15px] text-sea">{note}</p>}
      {currency === "INR" && !data.inr_live && <p className="mt-3 text-[13px] text-ink-soft">Rupee amounts use an approximate rate (the live rate couldn't be reached).</p>}

      <dl className="mt-8 grid gap-x-8 gap-y-6 border-y border-line py-6 sm:grid-cols-2 lg:grid-cols-4">
        <div>
          <dt className="text-[14px] text-ink-soft">{k.full_year ? "Last 12 months" : "Sales so far"}</dt>
          <dd className="mt-1 font-display text-[34px] font-semibold leading-none">{compact(k.last_12_months)}</dd>
          <p className="mt-1 text-[13px] text-ink-soft">{money(k.avg_week)} a week on average</p>
        </div>
        <div>
          <dt className="text-[14px] text-ink-soft">Last 4 weeks</dt>
          <dd className="mt-1 font-display text-[34px] font-semibold leading-none">{compact(k.last_4_weeks)}</dd>
          <p className={`mt-1 text-[13px] ${k.change_4_weeks > 0 ? "text-sea" : k.change_4_weeks < 0 ? "text-crimson" : "text-ink-soft"}`}>
            {k.change_4_weeks == null ? "Need 8 weeks to compare" : `${signed(k.change_4_weeks)} on the 4 weeks before`}
          </p>
        </div>
        {f?.available ? (
          <>
            <div>
              <dt className="text-[14px] text-ink-soft">Next 12 months (estimate)</dt>
              <dd className="mt-1 font-display text-[34px] font-semibold leading-none">{compact(f.next_12_months.expected)}</dd>
              <p className="mt-1 text-[13px] text-ink-soft">Likely {compact(f.next_12_months.low)} to {compact(f.next_12_months.high)}</p>
            </div>
            <div>
              <dt className="text-[14px] text-ink-soft">The year after (estimate)</dt>
              <dd className="mt-1 font-display text-[34px] font-semibold leading-none">{compact(f.year_2.expected)}</dd>
              <p className="mt-1 text-[13px] text-ink-soft">Likely {compact(f.year_2.low)} to {compact(f.year_2.high)}</p>
            </div>
          </>
        ) : (
          <div className="lg:col-span-2">
            <dt className="text-[14px] text-ink-soft">Forecast</dt>
            <dd className="mt-1 text-[15px]">{f?.reason}</dd>
          </div>
        )}
      </dl>

      {f?.available && (
        <p className="mt-3 max-w-[90ch] text-[13px] text-ink-soft">
          {conf}, based on {f.weeks_used} weeks{f.method === "year_on_year" ? `, comparing each week with the same week last year (${signed(f.growth_per_year)} a year)` : ` (${signed(f.growth_per_year)} a year trend)`}.
          {f.note ? ` ${f.note}` : ""} Estimates, not promises: "likely" means 8 in 10 simulated futures land in that range.
        </p>
      )}
      {f?.available && f.ml && (
        <p className="mt-2 max-w-[90ch] text-[13px] text-ink-soft">
          {f.ml.used ? (
            <>
              <span className="font-medium text-ink">Machine-learning forecast.</span>{" "}
              {f.ml.shape_only ? "The week-by-week line" : "These estimates"} come from GulfMix's model, trained on your {f.ml.days_used} days of sales
              {f.ml.accuracy ? ` and tested on your last ${f.ml.accuracy.weeks_tested} weeks: it was off by ${f.ml.accuracy.ml_error}% a week, against ${f.ml.accuracy.simple_error}% for the simple method` : ""}.
              {f.ml.drivers?.length ? ` What moves your sales most: ${f.ml.drivers.join(", ")}.` : ""}
              {f.ml.shape_only ? " With about a year of sales, the yearly totals still come from the simple method, which was more reliable that far ahead." : ""}
            </>
          ) : f.ml.reason ? `Machine-learning forecast not used: ${f.ml.reason}` : null}
        </p>
      )}

      <Targets rows={data.targets} company={company} branches={(data.branches || []).filter(Boolean)} rate={data.rate || 1}
        currency={currency} money={money} onSaved={() => load()} />

      {data.pace?.available && (
        <section aria-labelledby="pace-title" className="mt-12">
          <h2 id="pace-title" className="text-[26px] font-semibold">If sales keep this pace</h2>
          <p className="mt-2 max-w-[75ch] text-[15px] text-ink-soft">
            A scenario, not a promise: sales {data.pace.growth_per_month >= 0 ? "grow" : "shrink"} about {Math.abs(data.pace.growth_per_month)}% a month,
            based on {data.pace.basis}.{data.pace.confidence === "low" ? " With only a few weeks of sales this is a rough guide." : ""}
          </p>
          <dl className="mt-5 grid gap-x-8 gap-y-4 sm:grid-cols-4">
            {[["Next month", data.pace.next_month], ["Next 3 months", data.pace.next_3_months], ["Next 6 months", data.pace.next_6_months],
              ["Next 12 months", data.pace.next_12_months.expected]].map(([label, v]) => (
              <div key={label}>
                <dt className="text-[14px] text-ink-soft">{label}</dt>
                <dd className="mt-1 font-display text-[28px] font-semibold leading-none">{compact(v)}</dd>
              </div>
            ))}
          </dl>
          <div className="mt-5 flex h-24 items-end gap-1.5" aria-hidden>
            {data.pace.monthly.map((m) => {
              const top = Math.max(...data.pace.monthly.map((x) => x.amount)) || 1;
              return <div key={m.month} title={`${new Date(m.month + "T00:00:00").toLocaleDateString(undefined, { month: "short", year: "numeric" })}: ${money(m.amount)}`}
                className="flex-1 rounded-t bg-sea/50" style={{ height: `${Math.max(4, (m.amount / top) * 100)}%` }} />;
            })}
          </div>
          <div className="mt-1 flex justify-between text-[12px] text-ink-soft">
            <span>{new Date(data.pace.monthly[0].month + "T00:00:00").toLocaleDateString(undefined, { month: "short", year: "2-digit" })}</span>
            <span>{new Date(data.pace.monthly[11].month + "T00:00:00").toLocaleDateString(undefined, { month: "short", year: "2-digit" })}</span>
          </div>
          <p className="mt-2 text-[13px] text-ink-soft">Range for the next 12 months: {compact(data.pace.next_12_months.low)} to {compact(data.pace.next_12_months.high)}.</p>
        </section>
      )}

      <section aria-labelledby="chart-title" className="mt-12">
        <h2 id="chart-title" className="text-[26px] font-semibold">Sales and complaints, week by week</h2>
        <div className="mt-4">
          <SalesChart series={data.series} forecast={f?.available ? f.weekly : []} money={money} compact={compact} />
        </div>
      </section>

      <section aria-labelledby="insights-title" className="mt-12 max-w-3xl">
        <h2 id="insights-title" className="text-[26px] font-semibold">What GulfMix noticed</h2>
        {data.insights.length ? (
          <ul className="mt-4 space-y-3">
            {data.insights.map((i, n) => (
              <li key={n} className="border-l-2 border-sea/60 pl-4 text-[17px] leading-relaxed">{i.text}</li>
            ))}
          </ul>
        ) : <p className="mt-2 text-[16px] text-ink-soft">Nothing stands out yet. Patterns show up as more weeks of sales and reviews come in.</p>}
        <p className="mt-3 text-[13px] text-ink-soft">These show sales and complaints moving together. They don't prove one caused the other.</p>
        <div className="mt-5">
          {aiEnabled && <Button variant="quiet" onClick={askAI} disabled={busy === "ai"}>{busy === "ai" ? "Writing a plan…" : "Turn this into a plan with AI"}</Button>}
          {explain && <div className="mt-4 rounded-2xl border border-line bg-card px-5 py-4 text-[15px] leading-relaxed"><AiText text={explain} /></div>}
        </div>
      </section>

      <Products p={data.products} money={money} />

      <MLInsights currency={currency} money={money} compact={compact} />

      <div className="mt-12 max-w-3xl"><AskSales currency={currency} aiEnabled={aiEnabled} /></div>

      {data.branch_table.length > 0 && (
        <section aria-labelledby="branches-title" className="mt-12">
          <h2 id="branches-title" className="text-[26px] font-semibold">Branches: Where to act first</h2>
          <p className="mt-1 text-[15px] text-ink-soft">Falling sales and rising complaints together come first. Last 4 weeks.</p>
          <div className="mt-4 overflow-x-auto">
            <table className="w-full min-w-[760px] text-left text-[15px]">
              <thead className="text-[13px] text-ink-soft">
                <tr className="border-b border-line">
                  <th className="py-2 pr-4 font-normal">Branch</th>
                  <th className="py-2 pr-4 text-right font-normal">Sales</th>
                  <th className="py-2 pr-4 text-right font-normal">Change</th>
                  <th className="py-2 pr-4 text-right font-normal">Vs other branches</th>
                  <th className="py-2 pr-4 text-right font-normal">Negative reviews</th>
                  <th className="py-2 pr-4 font-normal">Main complaint</th>
                  <th className="py-2 font-normal"><span className="sr-only">Status and actions</span></th>
                </tr>
              </thead>
              <tbody>
                {data.branch_table.map((b) => (
                  <tr key={b.branch} className="border-b border-line">
                    <td className="py-3 pr-4 font-medium">{b.branch}</td>
                    <td className="py-3 pr-4 text-right tabular-nums">{compact(b.last_4_weeks)}</td>
                    <td className={`py-3 pr-4 text-right tabular-nums ${b.sales_change < 0 ? "text-crimson" : ""}`} title={`Compared with ${b.compared_with}`}>{signed(b.sales_change)}</td>
                    <td className={`py-3 pr-4 text-right tabular-nums ${b.vs_other_branches < 0 ? "text-crimson" : ""}`}>{b.vs_other_branches == null ? "—" : signed(b.vs_other_branches, " pts")}</td>
                    <td className="py-3 pr-4 text-right tabular-nums">
                      {b.negative_share == null ? "—" : `${Math.round(b.negative_share)}%`}
                      {b.negative_change != null && <span className={`ml-1 text-[13px] ${b.negative_change > 0 ? "text-crimson" : "text-sea"}`}>({signed(Math.round(b.negative_change), " pts")})</span>}
                    </td>
                    <td className="py-3 pr-4 capitalize">{b.top_complaint || "—"}</td>
                    <td className="py-3">
                      <div className="flex items-center justify-end gap-2">
                        <span className={`rounded-full px-2.5 py-0.5 text-[13px] ${STATUS[b.status].cls}`}>{STATUS[b.status].label}</span>
                        {!data.sample && (
                          <Button variant="quiet" className="!px-3 !py-1 text-[13px]" onClick={() => setBranchReviews(b.branch)}>
                            {b.reviews ? "Refresh reviews" : "Get reviews"}
                          </Button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-2 text-[13px] text-ink-soft">
            Change compares with {data.branch_table[0]?.compared_with}. "Vs other branches" removes seasons that affect every branch.
          </p>
          {branchReviews && (
            <div className="mt-6">
              {!business && <p className="mb-2 text-[14px] text-crimson">Type your business name in the Business box at the top first, so GulfMix can find this branch on Google.</p>}
              <InstantAnalysis key={branchReviews} name={`${business} ${branchReviews}`.trim()} branch={branchReviews} mine
                autoReviews={autoReviews} dbAvailable={dbAvailable} business={business} aiEnabled={aiEnabled}
                onSaved={() => load()} />
            </div>
          )}
        </section>
      )}

      <section className="mt-14 flex flex-wrap items-center gap-3 border-t border-line pt-6 text-[14px] text-ink-soft">
        {fileInput}
        <Button variant="quiet" className="!px-4 !py-1.5 text-[14px]" onClick={() => fileRef.current?.click()} disabled={!!busy}>
          {busy === "upload" ? "Reading…" : "Upload more sales"}
        </Button>
        <label className="flex items-center gap-2">
          file in
          <select value={fileCurrency} onChange={(e) => setFileCurrency(e.target.value)} className="rounded-full border border-line bg-card px-3 py-1 text-ink">
            {CURRENCIES.map((c) => <option key={c}>{c}</option>)}
          </select>
        </label>
        {data.foodics?.available && !data.foodics.connected && <Button variant="quiet" className="!px-4 !py-1.5 text-[14px]" onClick={connectFoodics}>Connect Foodics</Button>}
        {data.foodics?.connected && <Button variant="quiet" className="!px-4 !py-1.5 text-[14px]" onClick={() => run("sync", () => api.foodicsSync())}>Sync Foodics now</Button>}
        {!data.sources?.includes("manual") && (
          <Button variant="quiet" className="!px-4 !py-1.5 text-[14px]" onClick={() => setTyping(!typing)} aria-expanded={typing}>
            {typing ? "Close" : "Type in a day's sales"}
          </Button>
        )}
        <Button variant="quiet" className="!px-4 !py-1.5 text-[14px]" onClick={() => run("export", () => api.exportExcel(currency))} disabled={!!busy}>
          {busy === "export" ? "Preparing…" : "Download Excel"}
        </Button>
        <Button variant="quiet" className="!px-4 !py-1.5 text-[14px]" onClick={clear}>Remove all sales</Button>
        {typing && <div className="w-full"><ManualSales company={company} compact onSaved={() => load()} /></div>}
      </section>
    </div>
  );
}
