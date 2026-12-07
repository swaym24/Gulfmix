import { useEffect, useMemo, useState } from "react";
import { api } from "../lib/api";

const fmtDay = (d) => new Date(d + "T00:00:00").toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short", year: "numeric" });
const signed = (v) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v)}%`;

/** What complaints cost (with a what-if), and unusual days. Loaded after the main dashboard because the models take a moment. */
export default function MLInsights({ currency, money, compact }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [cuts, setCuts] = useState({});
  const [showAll, setShowAll] = useState(false);

  useEffect(() => {
    setData(null); setError("");
    api.salesML(currency).then(setData).catch((e) => setError(e.message));
  }, [currency]);

  const cc = data?.complaints;
  const costly = (cc?.effects || []).filter((e) => e.clear);
  const whatIf = useMemo(() => {
    if (!cc?.available) return null;
    // gain from cutting each topic's complaint share by `cuts[topic]` points: exp(-coef * points/100) - 1
    let factor = 1;
    costly.forEach((e) => { factor *= Math.exp(-e.coef * ((cuts[e.topic] || 0) / 100)); });
    return { pct: (factor - 1) * 100, amount: (factor - 1) * (cc.annual_sales || 0) };
  }, [cc, cuts, costly]);

  if (error) return <p className="mt-12 text-[15px] text-ink-soft">The machine-learning views couldn't load: {error}</p>;
  if (!data) return <p className="mt-12 text-[15px] text-ink-soft">Running GulfMix's models on your sales…</p>;
  const un = data.unusual;

  return (
    <>
      <section aria-labelledby="cost-title" className="mt-12 max-w-4xl">
        <h2 id="cost-title" className="text-[26px] font-semibold">What complaints cost you</h2>
        {!cc.available ? <p className="mt-2 text-[15px] text-ink-soft">{cc.reason}</p> : (
          <>
            <p className="mt-2 max-w-[70ch] text-[15px] text-ink-soft">
              A regression on your {cc.days} days of sales{cc.branches > 1 ? ` at ${cc.branches} branches` : ""} and {cc.negative_reviews} complaints.
              It compares days with more complaints about one topic with comparable days (same branch, weekday, season, holidays) that had fewer.
            </p>
            {cc.measurable === false ? (
              <>
                <p className="mt-4 max-w-[70ch] rounded-xl border border-line bg-card p-4 text-[15px]">{cc.why}</p>
                <table className="mt-5 w-full max-w-xl text-left text-[15px]">
                  <thead className="text-[13px] text-ink-soft">
                    <tr className="border-b border-line">
                      <th className="py-2 pr-4 font-normal">Complaints about</th>
                      <th className="py-2 font-normal">Share of reviews in the last 8 weeks</th>
                    </tr>
                  </thead>
                  <tbody>
                    {cc.effects.map((e) => (
                      <tr key={e.topic} className="border-b border-line">
                        <td className="py-2.5 pr-4 font-medium">{e.label}</td>
                        <td className="py-2.5">{e.recent_share}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </>
            ) : (<>
            <table className="mt-5 w-full text-left text-[15px]">
              <thead className="text-[13px] text-ink-soft">
                <tr className="border-b border-line">
                  <th className="py-2 pr-4 font-normal">Complaints about</th>
                  <th className="py-2 pr-4 font-normal">Sales when they rise 10 points</th>
                  <th className="py-2 pr-4 font-normal">Share of reviews now</th>
                  <th className="py-2 font-normal">Estimated cost a year</th>
                </tr>
              </thead>
              <tbody>
                {cc.effects.map((e) => (
                  <tr key={e.topic} className="border-b border-line">
                    <td className="py-2.5 pr-4 font-medium">{e.label}</td>
                    <td className="py-2.5 pr-4">
                      <span className={e.clear ? "text-crimson" : ""}>{signed(e.per_10_points)}</span>
                      <span className="ml-2 text-[13px] text-ink-soft">({signed(e.low_pct)} to {signed(e.high_pct)})</span>
                    </td>
                    <td className="py-2.5 pr-4">{e.recent_share}%</td>
                    <td className="py-2.5">{e.cost_per_year ? <span className="font-medium">{money(e.cost_per_year)}</span>
                      : <span className="text-[13px] text-ink-soft">{e.measurable === false ? "Too few reviews to measure" : "No clear cost"}</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="mt-2 text-[13px] text-ink-soft">
              Ranges are 90% bootstrap ranges. "No clear cost" means the range includes zero. This shows how sales and complaints move together, not proof that one causes the other.
              {cc.validation ? ` Out of sample, adding complaints changed the model's daily error from ${cc.validation.error_without}% to ${cc.validation.error_with_complaints}% on your last ${cc.validation.days_tested} days.` : ""}
            </p>
            </>)}

            {costly.length > 0 && (
              <div className="mt-6 rounded-2xl border border-line bg-card p-6">
                <h3 className="text-[18px] font-semibold">What if you fixed it?</h3>
                <div className="mt-4 space-y-4">
                  {costly.map((e) => (
                    <label key={e.topic} className="block">
                      <span className="flex justify-between text-[15px]">
                        <span>Cut {e.label.toLowerCase()} complaints by</span>
                        <span className="font-medium">{cuts[e.topic] || 0} points <span className="text-ink-soft">(from {e.recent_share}% to {Math.max(0, e.recent_share - (cuts[e.topic] || 0)).toFixed(1)}%)</span></span>
                      </span>
                      <input type="range" min="0" max={Math.ceil(e.recent_share)} step="0.5" value={cuts[e.topic] || 0}
                        onChange={(ev) => setCuts({ ...cuts, [e.topic]: Number(ev.target.value) })}
                        className="mt-2 w-full accent-[var(--color-sea)]" />
                    </label>
                  ))}
                </div>
                <p className="mt-4 text-[17px]">
                  About <span className="font-semibold">{money(whatIf.amount)}</span> more a year
                  <span className="text-ink-soft"> ({whatIf.pct >= 0 ? "+" : ""}{whatIf.pct.toFixed(1)}% on your last 12 months of {compact(cc.annual_sales)})</span>
                </p>
              </div>
            )}
          </>
        )}
      </section>

      <section aria-labelledby="unusual-title" className="mt-12 max-w-4xl">
        <h2 id="unusual-title" className="text-[26px] font-semibold">Unusual days</h2>
        {!un.available ? <p className="mt-2 text-[15px] text-ink-soft">{un.reason}</p> : (
          <>
            <p className="mt-2 max-w-[70ch] text-[15px] text-ink-soft">
              GulfMix's model predicts every day from its weekday, payday, holidays, season and last year, using only other days. A normal day lands within
              about {un.typical_error}% of the prediction. These days were far off ({un.rule}).
            </p>
            {(showAll ? un.all : un.recent).length ? (
              <ul className="mt-5 divide-y divide-line border-y border-line">
                {(showAll ? un.all : un.recent).map((x) => (
                  <li key={x.day} className="grid gap-1 py-3 sm:grid-cols-[200px_minmax(0,1fr)_auto] sm:items-baseline sm:gap-6">
                    <span className="text-[15px] font-medium">{fmtDay(x.day)}</span>
                    <span className="text-[15px]">
                      {money(x.actual_amount)} <span className="text-ink-soft">vs {money(x.expected_amount)} expected</span>
                      {x.reasons.length > 0 && <span className="block text-[13px] text-ink-soft">{x.explained ? "Explained: " : "Around then: "}{x.reasons.join(", ")}</span>}
                    </span>
                    <span className={`text-[15px] font-medium ${x.direction === "high" ? "text-sea" : "text-crimson"}`}>{signed(x.gap_pct)}</span>
                  </li>
                ))}
              </ul>
            ) : <p className="mt-4 text-[15px]">No unusual days in the last {un.recent_days} days.</p>}
            {(un.all || []).length > un.recent.length && (
              <button onClick={() => setShowAll(!showAll)} aria-expanded={showAll}
                className="mt-3 text-[15px] underline underline-offset-4 hover:text-sea">
                {showAll ? `Show only the last ${un.recent_days} days` : `Show all ${un.all.length} unusual days`}
              </button>
            )}
            <p className="mt-2 text-[13px] text-ink-soft">
              {un.unusual_total} unexplained unusual day{un.unusual_total === 1 ? "" : "s"} in {un.days_checked} days checked{un.explained_total ? `, plus ${un.explained_total} on holidays like Eid` : ""}.
              A big catering order, a closed kitchen or a delivery-app outage usually shows up here.
            </p>
          </>
        )}
      </section>
    </>
  );
}
