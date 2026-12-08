import { useEffect, useState } from "react";
import AiText from "../components/AiText";
import { api, getWorkspaceKey, loadPref, savePref } from "../lib/api";
import { Button, ErrorNote } from "../components/ui";
import AskSales from "../components/AskSales";

const CURRENCIES = ["AED", "USD", "INR"];
const fmtDay = (d, opts = { day: "numeric", month: "short" }) => new Date(d + "T00:00:00").toLocaleDateString(undefined, opts);
const signed = (v) => (v == null ? "—" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v)}%`);
const tone = (v) => (v > 0 ? "text-sea" : v < 0 ? "text-crimson" : "text-ink-soft");

function Compare({ rows, money, title }) {
  if (!rows.length) return null;
  return (
    <section>
      <h2 className="text-[22px] font-semibold">{title}</h2>
      <table className="mt-3 w-full text-left text-[15px]">
        <thead className="text-[13px] text-ink-soft">
          <tr className="border-b border-line">
            <th className="py-2 pr-4 font-normal"><span className="sr-only">Name</span></th>
            <th className="py-2 pr-4 text-right font-normal">This week</th>
            <th className="py-2 pr-4 text-right font-normal">Vs last week</th>
            <th className="py-2 text-right font-normal">Vs last year</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.name} className="border-b border-line">
              <td className="py-2.5 pr-4 capitalize">{r.name}</td>
              <td className="py-2.5 pr-4 text-right tabular-nums">{money(r.amount)}</td>
              <td className={`py-2.5 pr-4 text-right tabular-nums ${tone(r.vs_last_week)}`}>{signed(r.vs_last_week)}</td>
              <td className={`py-2.5 text-right tabular-nums ${tone(r.vs_last_year)}`}>{signed(r.vs_last_year)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

/** One week of sales: compared with the week before and the same week last year. */
export default function Report({ company, dbAvailable, aiEnabled, go }) {
  const [currency, setCurrency] = useState(() => loadPref("gulfmix.currency", company?.currency || "AED"));
  const [week, setWeek] = useState("");
  const [rep, setRep] = useState(null);
  const [summary, setSummary] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = (cur = currency, wk = week) => {
    if (!getWorkspaceKey()) { setRep({ has_sales: false }); return; }
    setSummary("");
    api.salesWeekly(cur, wk).then(setRep).catch((e) => setError(e.message));
  };
  useEffect(() => { if (dbAvailable) load(); }, [dbAvailable]);   // eslint-disable-line react-hooks/exhaustive-deps

  const locale = currency === "INR" ? "en-IN" : "en-AE";
  const money = (v) => new Intl.NumberFormat(locale, { style: "currency", currency, maximumFractionDigits: 0 }).format(v || 0);

  async function writeSummary() {
    setBusy(true); setError("");
    try { setSummary((await api.weeklyAI(currency, rep.week)).text); } catch (e) { setError(e.message); } finally { setBusy(false); }
  }

  if (!dbAvailable) return <p className="text-[17px] text-ink-soft">The weekly report needs the database. Check that the backend is running.</p>;
  if (!rep) return <p className="text-[17px] text-ink-soft">Loading the week…</p>;
  if (!rep.has_sales) {
    return (
      <section className="max-w-3xl">
        <h1 className="text-[40px] font-semibold leading-[1.02] sm:text-[52px]">Weekly report</h1>
        <p className="mt-3 max-w-[60ch] text-[17px] text-ink-soft">
          Every week: how sales went against last week and last year, by branch, channel and day, plus next week's estimate.
        </p>
        <Button className="mt-6" onClick={() => go("sales")}>Add your sales</Button>
      </section>
    );
  }

  const maxDay = Math.max(...rep.days.map((d) => d.amount), 1);
  const maxWeek = Math.max(...rep.recent_weeks.map((d) => d.amount), 1);

  return (
    <div>
      <section className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-[15px] text-ink-soft">Weekly report{company?.name ? `, ${company.name}` : ""}</p>
          <h1 className="mt-1 max-w-[26ch] text-[40px] font-semibold leading-[1.05] sm:text-[50px]">
            {money(rep.total)} in the week of {fmtDay(rep.week)}
            {rep.vs_last_week != null && <span className={tone(rep.vs_last_week)}>, {signed(rep.vs_last_week)}</span>}
          </h1>
        </div>
        <div className="no-print flex flex-wrap items-center gap-2">
          <Button variant="quiet" className="!px-4 !py-1.5 text-[14px]" onClick={() => window.print()}>Download PDF</Button>
          <label className="flex items-center gap-2 text-[14px] text-ink-soft">
            Week
            <select value={rep.week} onChange={(e) => { setWeek(e.target.value); load(currency, e.target.value); }}
              className="rounded-full border border-line bg-card px-3 py-1.5 text-ink">
              {rep.weeks.map((w) => <option key={w} value={w}>{fmtDay(w, { day: "numeric", month: "short", year: "numeric" })}</option>)}
            </select>
          </label>
          <div role="group" aria-label="Show money in" className="flex rounded-full border border-line p-0.5">
            {CURRENCIES.map((c) => (
              <button key={c} aria-pressed={currency === c} onClick={() => { setCurrency(c); savePref("gulfmix.currency", c); load(c, rep.week); }}
                className={`rounded-full px-3.5 py-1 text-[14px] ${currency === c ? "bg-ink text-paper" : "text-ink-soft hover:text-ink"}`}>{c}</button>
            ))}
          </div>
        </div>
      </section>
      {rep.sample && <p className="mt-4 text-[14px] text-ink-soft">Sample data for a made-up café. Remove it under Insights, Your sales.</p>}
      <ErrorNote>{error}</ErrorNote>

      <dl className="mt-8 grid gap-x-8 gap-y-6 border-y border-line py-6 sm:grid-cols-2 lg:grid-cols-4">
        <div>
          <dt className="text-[14px] text-ink-soft">Vs the week before</dt>
          <dd className={`mt-1 font-display text-[32px] font-semibold leading-none ${tone(rep.vs_last_week)}`}>{signed(rep.vs_last_week)}</dd>
          <p className="mt-1 text-[13px] text-ink-soft">{money(rep.last_week_total)} the week before</p>
        </div>
        <div>
          <dt className="text-[14px] text-ink-soft">Vs the same week last year</dt>
          <dd className={`mt-1 font-display text-[32px] font-semibold leading-none ${tone(rep.vs_last_year)}`}>{signed(rep.vs_last_year)}</dd>
          <p className="mt-1 text-[13px] text-ink-soft">{rep.last_year_total != null ? `${money(rep.last_year_total)} last year` : "No sales from a year ago yet"}</p>
        </div>
        <div>
          <dt className="text-[14px] text-ink-soft">Orders and average order</dt>
          <dd className="mt-1 font-display text-[32px] font-semibold leading-none">{rep.orders != null ? rep.orders.toLocaleString() : "—"}</dd>
          <p className="mt-1 text-[13px] text-ink-soft">
            {rep.avg_ticket != null ? `${money(rep.avg_ticket)} per order` : "Add an orders column to see this"}
            {rep.orders_vs_last_week != null ? `, orders ${signed(rep.orders_vs_last_week)}` : ""}
          </p>
        </div>
        <div>
          <dt className="text-[14px] text-ink-soft">Next week (estimate)</dt>
          <dd className="mt-1 font-display text-[32px] font-semibold leading-none">{rep.next_week_estimate != null ? money(rep.next_week_estimate) : "—"}</dd>
          <p className="mt-1 text-[13px] text-ink-soft">
            Year to date {money(rep.year_to_date)}{rep.year_to_date_vs_last_year != null ? `, ${signed(rep.year_to_date_vs_last_year)} on last year` : ""}
          </p>
        </div>
      </dl>

      <div className="mt-12 grid gap-12 lg:grid-cols-2">
        <section aria-labelledby="days-title">
          <h2 id="days-title" className="text-[22px] font-semibold">Day by day</h2>
          <ul className="mt-4 space-y-2.5">
            {rep.days.map((d) => (
              <li key={d.day} className="grid grid-cols-[96px_minmax(0,1fr)_110px] items-center gap-3 text-[15px]">
                <span>{d.weekday.slice(0, 3)} {fmtDay(d.day, { day: "numeric" })}</span>
                <span className="h-3 rounded-full bg-well"><span className={`block h-3 rounded-full ${d.day === rep.best_day?.day ? "bg-sea" : d.day === rep.worst_day?.day ? "bg-crimson/70" : "bg-stone"}`}
                  style={{ width: `${(d.amount / maxDay) * 100}%` }} /></span>
                <span className="text-right tabular-nums">{money(d.amount)}</span>
              </li>
            ))}
          </ul>
          {rep.best_day && <p className="mt-3 text-[14px] text-ink-soft">Best day {rep.best_day.weekday}, quietest {rep.worst_day.weekday}.</p>}
        </section>
        <section aria-labelledby="weeks-title">
          <h2 id="weeks-title" className="text-[22px] font-semibold">Recent weeks</h2>
          <div className="mt-4 flex h-[170px] items-end gap-2" role="img" aria-label="Sales for the last weeks">
            {rep.recent_weeks.map((w) => (
              <div key={w.week} className="flex flex-1 flex-col items-center gap-1.5" title={`${fmtDay(w.week)}: ${money(w.amount)}`}>
                <div className={`w-full rounded-t-md ${w.week === rep.week ? "bg-sea" : "bg-stone/70"}`} style={{ height: `${(w.amount / maxWeek) * 140}px` }} />
                <span className="text-[11px] text-ink-soft">{fmtDay(w.week)}</span>
              </div>
            ))}
          </div>
        </section>
      </div>

      <div className="mt-12 grid gap-12 lg:grid-cols-2">
        <Compare rows={rep.by_branch} money={money} title="Branches" />
        <Compare rows={rep.by_channel} money={money} title="Channels" />
      </div>

      <section aria-labelledby="summary-title" className="mt-12 max-w-3xl">
        <h2 id="summary-title" className="text-[22px] font-semibold">The week in words</h2>
        {aiEnabled ? (
          <>
            {!summary && <Button className="mt-3" onClick={writeSummary} disabled={busy}>{busy ? "Writing…" : "Write this week's summary"}</Button>}
            {summary && <div className="mt-3 rounded-2xl border border-line bg-card px-5 py-4 text-[15.5px] leading-relaxed"><AiText text={summary} /></div>}
          </>
        ) : <p className="mt-2 text-[14px] text-ink-soft">The written summary needs the AI key in the backend settings.</p>}
      </section>

      <div className="no-print mt-12 max-w-3xl"><AskSales currency={currency} aiEnabled={aiEnabled} /></div>
    </div>
  );
}
