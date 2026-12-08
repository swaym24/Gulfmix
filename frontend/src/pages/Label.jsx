import { useCallback, useEffect, useState } from "react";
import { api } from "../lib/api";
import { SENTIMENT_STYLE } from "../lib/samples";
import ShowInEnglish from "../components/ShowInEnglish";

const CHOICES = [["negative", "1"], ["neutral", "2"], ["positive", "3"]];
const pct = (x) => `${Math.round(x * 100)}%`;

/** GulfMix staff only: check real client reviews one at a time. Each answer measures the model on real customers
 *  and becomes training data (GulfMix_Distill.ipynb). The model's own guess isn't shown, so it can't sway the answer. */
export default function Label({ user, go }) {
  const [queue, setQueue] = useState([]);
  const [acc, setAcc] = useState(null);
  const [done, setDone] = useState(0);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true); setError("");
    try {
      const r = await api.labelQueue();
      setQueue(r.reviews); setAcc(r.accuracy);
    } catch (e) { setError(e.message); } finally { setLoading(false); }
  }, []);
  useEffect(() => { if (user?.is_admin) load(); }, [user?.is_admin, load]);

  const current = queue[0];
  const answer = useCallback(async (sentiment) => {
    if (!current) return;
    const rest = queue.slice(1);
    setQueue(rest);
    if (sentiment !== "skip") setDone((n) => n + 1);
    try { await api.label(current.id, sentiment); } catch (e) { setError(e.message); }
    if (rest.length < 3) load();
  }, [current, queue, load]);

  useEffect(() => {
    const onKey = (e) => {
      if (e.target.closest("input, textarea, select")) return;
      const hit = CHOICES.find(([, k]) => k === e.key);
      if (hit) answer(hit[0]);
      if (e.key === "s" || e.key === "0") answer("skip");
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [answer]);

  if (!user?.is_admin) {
    return <p className="text-[17px] text-ink-soft">This page is for GulfMix staff. Add your sign-in email to ADMIN_EMAILS in the backend settings.</p>;
  }

  return (
    <div className="max-w-3xl">
      <button onClick={() => go("account")} className="text-[14px] text-ink-soft underline underline-offset-4 hover:text-ink">Back to account</button>
      <h1 className="mt-4 text-[40px] font-semibold leading-[1.02] sm:text-[52px]">Label reviews</h1>
      <p className="mt-3 max-w-[65ch] text-[16px] text-ink-soft">
        Real reviews from client companies that nobody has checked yet. Pick what each one really is: press 1, 2 or 3, or S to skip.
        Each answer measures the model on real customers and teaches the next version.
      </p>

      {acc?.checked > 0 && (
        <dl className="mt-6 grid gap-6 border-y border-line py-5 sm:grid-cols-3">
          <div>
            <dt className="text-[14px] text-ink-soft">Model right now</dt>
            <dd className={`mt-1 font-display text-[34px] font-semibold leading-none ${acc.model_now.accuracy >= acc.target ? "text-sea" : "text-crimson"}`}>{pct(acc.model_now.accuracy)}</dd>
            <dd className="mt-1 text-[13px] text-ink-soft">{acc.enough ? `likely ${pct(acc.model_now.low)} to ${pct(acc.model_now.high)}, target ${pct(acc.target)}` : "check 50+ for a number you can trust"}</dd>
          </div>
          <div>
            <dt className="text-[14px] text-ink-soft">Keyword rules, same reviews</dt>
            <dd className="mt-1 font-display text-[34px] font-semibold leading-none">{pct(acc.keyword_rules.accuracy)}</dd>
          </div>
          <div>
            <dt className="text-[14px] text-ink-soft">Checked so far</dt>
            <dd className="mt-1 font-display text-[34px] font-semibold leading-none">{acc.checked + done}</dd>
            <dd className="mt-1 text-[13px] text-ink-soft">{done} this session</dd>
          </div>
        </dl>
      )}

      {error && <p role="alert" className="mt-4 text-[15px] text-crimson">{error}</p>}

      {loading && !current ? <p className="mt-8 text-[15px] text-ink-soft">Loading reviews…</p>
        : !current ? (
          <p className="mt-8 rounded-xl border border-line bg-card p-5 text-[16px]">
            Nothing left to check. When clients link Google or upload reviews, new ones appear here.
          </p>
        ) : (
          <div className="mt-8 rounded-2xl border border-line bg-card p-6">
            <p className="text-[13px] text-ink-soft">{current.style} · about {current.topic}</p>
            <p dir="auto" className="mt-2 text-[22px] leading-snug">{current.text}</p>
            <ShowInEnglish key={current.id} text={current.text} style={current.style} />
            <div className="mt-6 flex flex-wrap gap-3">
              {CHOICES.map(([s, k]) => (
                <button key={s} onClick={() => answer(s)}
                  className="flex items-center gap-2 rounded-full border border-line px-5 py-2.5 text-[16px] hover:border-ink">
                  <i aria-hidden className={`h-2.5 w-2.5 rounded-full ${SENTIMENT_STYLE[s].bg}`} />
                  {SENTIMENT_STYLE[s].label} <kbd className="text-[12px] text-ink-soft">{k}</kbd>
                </button>
              ))}
              <button onClick={() => answer("skip")} className="px-3 py-2.5 text-[15px] text-ink-soft underline underline-offset-4 hover:text-ink">Skip <kbd className="text-[12px]">S</kbd></button>
            </div>
          </div>
        )}

      <button onClick={() => api.downloadAllChecked().catch((e) => setError(e.message))}
        className="mt-8 text-[14px] underline underline-offset-4 hover:text-ink">Download every checked review (CSV, for GulfMix_Distill.ipynb)</button>
    </div>
  );
}
