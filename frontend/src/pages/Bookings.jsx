import { useEffect, useState } from "react";
import { api, getWorkspaceKey, loadPref } from "../lib/api";
import { Button, ErrorNote } from "../components/ui";
import BookingsSetup from "../components/BookingsSetup";

const LEVEL = { high: "bg-crimson/15 text-crimson", medium: "bg-date/25 text-ink", low: "bg-sea/15 text-sea" };
const pct = (v) => (v == null ? "—" : `${v}%`);
const change = (a, b) => (a == null || b == null ? null : Math.round((a - b) * 10) / 10);

/** Appointments: kept, missed and cancelled; who's likely not to come; how many bookings are coming. */
export default function Bookings({ company, dbAvailable }) {
  const currency = loadPref("gulfmix.currency", company?.currency || "AED");
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [adding, setAdding] = useState(false);
  const branches = company?.branches?.map((b) => b.name) || [];
  const money = (v) => new Intl.NumberFormat(currency === "INR" ? "en-IN" : "en-AE", { style: "currency", currency, maximumFractionDigits: 0 }).format(v || 0);

  const load = () => {
    if (!getWorkspaceKey()) { setData({ has_bookings: false }); return; }
    api.bookingsDashboard(currency).then(setData).catch((e) => setError(e.message));
  };
  useEffect(() => { if (dbAvailable) load(); }, [dbAvailable]);   // eslint-disable-line react-hooks/exhaustive-deps

  if (!dbAvailable) return <p className="text-[17px] text-ink-soft">Appointments need the database. Check that the backend is running.</p>;
  if (!data) return <p className="text-[17px] text-ink-soft">Loading your appointments…</p>;

  if (!data.has_bookings) {
    return (
      <div className="max-w-4xl">
        <h1 className="text-[40px] font-semibold leading-[1.02] sm:text-[52px]">Appointments</h1>
        <p className="mt-3 max-w-[62ch] text-[17px] text-ink-soft">
          See how many bookings turn up, which upcoming ones are likely to be no-shows, and how many appointments are coming.
        </p>
        <ErrorNote>{error}</ErrorNote>
        <div className="mt-8 rounded-2xl border border-line bg-card p-6"><BookingsSetup branches={branches} onSaved={load} showSample /></div>
      </div>
    );
  }

  const s = data.summary, m = data.model, f = data.forecast;
  const last = s.last_30, before = s.before;
  const clear = async () => { if (window.confirm("Remove all appointments from GulfMix?")) { await api.bookingsClear(); load(); } };
  const maxWeek = Math.max(1, ...s.series.map((w) => w.completed + w.no_show + w.cancelled));

  return (
    <div>
      <section className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-[40px] font-semibold leading-[1.02] sm:text-[52px]">Appointments</h1>
          <p className="mt-2 text-[15px] text-ink-soft">Since {new Date(s.first_day + "T00:00:00").toLocaleDateString(undefined, { month: "short", year: "numeric" })}. Last 30 days compared with the 30 before.</p>
        </div>
        <Button variant="quiet" onClick={() => setAdding(!adding)} aria-expanded={adding}>{adding ? "Close" : "Add appointments"}</Button>
      </section>
      {data.sample && (
        <p className="mt-5 rounded-xl border border-date/50 bg-date/10 px-4 py-3 text-[15px]">
          This is sample data for a made-up two-branch salon. <button onClick={clear} className="underline underline-offset-4">Remove sample data</button>
        </p>
      )}
      {adding && <div className="mt-6 rounded-2xl border border-line bg-card p-6"><BookingsSetup branches={branches} onSaved={load} /></div>}
      <ErrorNote>{error}</ErrorNote>

      <dl className="mt-8 grid gap-x-8 gap-y-6 border-y border-line py-6 sm:grid-cols-2 lg:grid-cols-4">
        <div>
          <dt className="text-[14px] text-ink-soft">Booked</dt>
          <dd className="mt-1 font-display text-[34px] font-semibold leading-none">{last.booked}</dd>
          <p className="mt-1 text-[13px] text-ink-soft">{before.booked ? `${last.booked >= before.booked ? "+" : ""}${Math.round((last.booked / before.booked - 1) * 100)}% on the 30 days before` : " "}</p>
        </div>
        <div>
          <dt className="text-[14px] text-ink-soft">No-shows</dt>
          <dd className="mt-1 font-display text-[34px] font-semibold leading-none">{pct(last.noshow_rate)}</dd>
          <p className={`mt-1 text-[13px] ${change(last.noshow_rate, before.noshow_rate) > 0 ? "text-crimson" : "text-ink-soft"}`}>
            {last.no_show} missed{change(last.noshow_rate, before.noshow_rate) != null ? `, ${change(last.noshow_rate, before.noshow_rate) > 0 ? "+" : ""}${change(last.noshow_rate, before.noshow_rate)} pts` : ""}
          </p>
        </div>
        <div>
          <dt className="text-[14px] text-ink-soft">Cancelled</dt>
          <dd className="mt-1 font-display text-[34px] font-semibold leading-none">{pct(last.cancel_rate)}</dd>
          <p className="mt-1 text-[13px] text-ink-soft">{last.cancelled} cancelled</p>
        </div>
        <div>
          <dt className="text-[14px] text-ink-soft">{s.has_prices ? "Lost to no-shows" : "Coming up (14 days)"}</dt>
          <dd className="mt-1 font-display text-[34px] font-semibold leading-none">{s.has_prices ? money(last.lost) : s.upcoming_14}</dd>
          <p className="mt-1 text-[13px] text-ink-soft">{s.has_prices ? "in the last 30 days" : "bookings in the diary"}</p>
        </div>
      </dl>

      <section aria-labelledby="weeks-title" className="mt-12">
        <h2 id="weeks-title" className="text-[26px] font-semibold">Week by week</h2>
        <div className="mt-4 flex h-40 items-end gap-[2px]" role="img" aria-label="Appointments each week: came, no-shows and cancelled">
          {s.series.slice(-60).map((w) => (
            <div key={w.week} className="flex flex-1 flex-col-reverse" title={`Week of ${w.week}: ${w.completed} came, ${w.no_show} no-shows, ${w.cancelled} cancelled`}
              style={{ height: `${((w.completed + w.no_show + w.cancelled) / maxWeek) * 100}%` }}>
              <div className="bg-sea/60" style={{ flex: w.completed }} />
              <div className="bg-crimson/70" style={{ flex: w.no_show }} />
              <div className="bg-ink-soft/40" style={{ flex: w.cancelled }} />
            </div>
          ))}
        </div>
        <div className="mt-2 flex flex-wrap gap-x-6 text-[13px] text-ink-soft">
          <span className="flex items-center gap-2"><i className="h-3 w-3 rounded-sm bg-sea/60" />Came</span>
          <span className="flex items-center gap-2"><i className="h-3 w-3 rounded-sm bg-crimson/70" />No-show</span>
          <span className="flex items-center gap-2"><i className="h-3 w-3 rounded-sm bg-ink-soft/40" />Cancelled</span>
        </div>
        {f.available && (
          <p className="mt-4 max-w-[75ch] text-[15px]">
            {f.next_12_weeks ? <>About <span className="font-semibold">{Math.round(f.next_12_weeks).toLocaleString()}</span> appointments in the next 12 weeks. </> : null}
            At the current pace of {f.pace.growth_per_month >= 0 ? "+" : ""}{f.pace.growth_per_month}% a month (from {f.pace.basis}), about {Math.round(f.pace.next_month).toLocaleString()} next month.
          </p>
        )}
      </section>

      <section aria-labelledby="risk-title" className="mt-12">
        <h2 id="risk-title" className="text-[26px] font-semibold">Likely no-shows, next {m.horizon_days || 14} days</h2>
        {!m.available ? <p className="mt-2 text-[15px] text-ink-soft">{m.reason}</p> : (
          <>
            <p className="mt-2 max-w-[75ch] text-[15px] text-ink-soft">
              Of {m.upcoming_total} upcoming bookings, GulfMix expects about <span className="font-medium text-ink">{m.expected_noshows}</span> no-shows.
              A reminder call or a deposit for the high-risk ones is usually worth it.
            </p>
            {m.upcoming.length > 0 && (
              <ul className="mt-5 divide-y divide-line border-y border-line">
                {m.upcoming.slice(0, 15).map((u, i) => (
                  <li key={i} className="grid gap-1 py-3 sm:grid-cols-[170px_minmax(0,1fr)_auto] sm:items-baseline sm:gap-6">
                    <span className="text-[15px] font-medium">{new Date(u.start).toLocaleString(undefined, { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</span>
                    <span className="text-[15px]">
                      {[u.service, u.staff && `with ${u.staff}`, u.branch].filter(Boolean).join(", ") || "Appointment"}
                      {u.reasons.length > 0 && <span className="block text-[13px] text-ink-soft">Why: {u.reasons.join(", ")}</span>}
                    </span>
                    <span className={`w-fit rounded-full px-3 py-0.5 text-[13px] ${LEVEL[u.level]}`}>{u.risk}% risk</span>
                  </li>
                ))}
              </ul>
            )}
            <details className="mt-5 rounded-xl border border-line px-5 py-4 text-[14px]">
              <summary className="cursor-pointer font-medium">How good is this model?</summary>
              <p className="mt-3 text-ink-soft">
                A LightGBM model trained on your {m.trained_on.toLocaleString()} past appointments ({m.noshow_rate}% no-shows), using only what was known when each was booked.
                Tested on your newest {m.metrics.tested.toLocaleString()} appointments, which it hadn't seen:
              </p>
              <ul className="mt-2 list-disc space-y-1 pl-5">
                <li>Ranking (ROC AUC): <span className="font-medium">{m.metrics.auc}</span>, where 0.5 is guessing{m.metrics.auc_own_rate_rule ? ` and "each client's own past rate" scores ${m.metrics.auc_own_rate_rule}` : ""}.</li>
                <li>The riskiest 10% of bookings had a <span className="font-medium">{m.metrics.top10_noshow_rate}%</span> no-show rate, {m.metrics.lift_top10}× the average of {m.metrics.test_noshow_rate}%.</li>
                <li>Probability error (Brier): {m.metrics.brier}, against {m.metrics.brier_average_rule} for giving everyone the average.</li>
              </ul>
              <p className="mt-2 text-ink-soft">What it relies on most: {m.drivers.join(", ")}.</p>
            </details>
          </>
        )}
      </section>

      {(s.by_service.length > 0 || s.by_staff.length > 0) && (
        <section aria-labelledby="by-title" className="mt-12 grid gap-8 lg:grid-cols-2">
          <h2 id="by-title" className="sr-only">No-shows by service and staff</h2>
          {[["By service", s.by_service], ["By staff", s.by_staff]].map(([title, rows]) => rows.length > 0 && (
            <div key={title}>
              <h3 className="text-[20px] font-semibold">{title}</h3>
              <table className="mt-3 w-full text-left text-[15px]">
                <thead className="text-[13px] text-ink-soft"><tr className="border-b border-line"><th className="py-2 font-normal">Name</th><th className="py-2 font-normal">Appointments</th><th className="py-2 font-normal">No-show rate</th></tr></thead>
                <tbody>{rows.map((r) => <tr key={r.name} className="border-b border-line"><td className="py-2">{r.name}</td><td className="py-2">{r.appointments}</td><td className="py-2">{r.noshow_rate}%</td></tr>)}</tbody>
              </table>
            </div>
          ))}
        </section>
      )}
    </div>
  );
}
