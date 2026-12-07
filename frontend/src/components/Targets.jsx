import { useState } from "react";
import { api } from "../lib/api";
import { Button } from "./ui";

/** This month's sales targets (whole company and each branch): progress, where the month is heading, what's needed a day. */
export default function Targets({ rows, company, branches, rate, currency, money, onSaved }) {
  const month = rows?.[0]?.month || new Date().toISOString().slice(0, 7);
  const monthName = new Date(`${month}-01T00:00:00`).toLocaleDateString(undefined, { month: "long", year: "numeric" });
  const [editing, setEditing] = useState(false);
  const [existing, setExisting] = useState(company?.targets || {});
  const keys = ["", ...branches];
  const [values, setValues] = useState(() => Object.fromEntries(keys.map((b) => {
    const v = existing[b ? `${month}|${b}` : month];
    return [b, v ? String(Math.round(v * rate)) : ""];
  })));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function save() {
    setBusy(true); setError("");
    try {
      const t = { ...existing };
      for (const b of keys) {
        const k = b ? `${month}|${b}` : month;
        const n = Number(String(values[b] || "").replace(/[^\d.]/g, ""));
        if (n > 0) t[k] = n / rate; else delete t[k];       // stored in AED, typed in the currency on screen
      }
      const saved = await api.patchCompany({ targets: t });
      setExisting(saved.targets || t); setEditing(false); onSaved?.();
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }

  return (
    <section aria-labelledby="targets-title" className="mt-12">
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <h2 id="targets-title" className="text-[26px] font-semibold">{monthName} targets</h2>
        <button onClick={() => setEditing(!editing)} aria-expanded={editing} className="text-[15px] underline underline-offset-4 hover:text-sea">
          {editing ? "Close" : rows?.length ? "Change targets" : "Set a target"}
        </button>
      </div>
      {!rows?.length && !editing && (
        <p className="mt-2 text-[15px] text-ink-soft">Set a sales target for the month and GulfMix tracks it every day: how far along you are, where the month is heading and what's needed each remaining day.</p>
      )}
      {rows?.length > 0 && (
        <ul className="mt-5 space-y-5">
          {rows.map((t) => {
            const done = Math.min(100, (t.so_far / t.target) * 100);
            const head = Math.min(100, (t.heading_for / t.target) * 100);
            return (
              <li key={t.branch || "all"}>
                <div className="flex flex-wrap items-baseline justify-between gap-2 text-[15px]">
                  <span className="font-medium">{t.branch || "Whole company"}: {money(t.so_far)} of {money(t.target)}</span>
                  <span className={t.on_track ? "text-sea" : "text-crimson"}>
                    {t.on_track ? `On track: heading for ${money(t.heading_for)}` : `Behind: heading for ${money(t.heading_for)}, ${money(-t.gap)} short`}
                  </span>
                </div>
                <div className="relative mt-2 h-3 overflow-hidden rounded-full bg-line" role="img"
                  aria-label={`${Math.round(done)}% done, heading for ${Math.round((t.heading_for / t.target) * 100)}% of the target`}>
                  <div className="absolute inset-y-0 left-0 bg-sea/30" style={{ width: `${head}%` }} />
                  <div className="absolute inset-y-0 left-0 bg-sea" style={{ width: `${done}%` }} />
                </div>
                <p className="mt-1 text-[13px] text-ink-soft">
                  {t.days_left ? `${t.days_left} days left. ${t.on_track ? "Keep" : "Needs"} about ${money(t.needed_per_day)} a day${t.on_track ? " to stay on target" : " from now on"}.` : "The month is over."}
                  {" "}Light bar: where the month is heading if each remaining day sells like the same weekday did recently.
                </p>
              </li>
            );
          })}
        </ul>
      )}
      {editing && (
        <div className="mt-5 rounded-2xl border border-line bg-card p-5">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {keys.map((b) => (
              <label key={b || "all"} className="text-[14px]">
                <span className="font-medium">{b || "Whole company"}</span> ({currency})
                <input inputMode="decimal" value={values[b] || ""} onChange={(e) => setValues({ ...values, [b]: e.target.value })}
                  placeholder={b ? "Optional" : "e.g. 550000"}
                  className="mt-1 w-full rounded-lg border border-line bg-paper px-3 py-2 text-[15px] focus:border-ink focus:outline-none" />
              </label>
            ))}
          </div>
          {error && <p role="alert" className="mt-3 text-[14px] text-crimson">{error}</p>}
          <Button className="mt-4" onClick={save} disabled={busy}>{busy ? "Saving…" : `Save ${monthName} targets`}</Button>
        </div>
      )}
    </section>
  );
}
