import { useState } from "react";
import { api, loadPref, savePref } from "../lib/api";
import { EXAMPLES, SENTIMENT_STYLE, STYLE_LABEL } from "../lib/samples";
import { Button, ErrorNote, MarkedText, ScriptLegend, SentimentBar } from "../components/ui";
import ReplyBox from "../components/ReplyBox";

const LANGUAGES = ["English", "Arabic", "Hindi", "Urdu", "Marathi", "Malayalam", "Tamil", "Bengali", "Tagalog", "Russian", "French"];

export default function CheckReview({ business, aiEnabled }) {
  const [text, setText] = useState("");
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [english, setEnglish] = useState({ text: "", busy: false, error: "" });
  const [lang, setLang] = useState(() => loadPref("gulfmix.lang", "English"));

  async function check(value = text) {
    if (!value.trim()) return;
    setBusy(true); setError(""); setEnglish({ text: "", busy: false, error: "" });
    try {
      const r = await api.analyze(value);
      setResult(r);
      if (aiEnabled && (r.style !== "english" || lang !== "English")) translate(r.text);
    } catch (e) {
      setError(e.message); setResult(null);
    } finally {
      setBusy(false);
    }
  }

  async function translate(value, language = lang) {
    setEnglish({ text: "", busy: true, error: "" });
    try {
      const [t] = (await api.translate([value], language)).translations;
      setEnglish({ text: t, busy: false, error: "" });
    } catch (e) {
      setEnglish({ text: "", busy: false, error: e.message });
    }
  }

  const s = result && SENTIMENT_STYLE[result.sentiment];

  return (
    <div className="grid gap-10 lg:grid-cols-[minmax(0,1fr)_320px]">
      <section aria-labelledby="check-title">
        <h1 id="check-title" className="max-w-[22ch] text-[40px] font-semibold leading-[1.02] sm:text-[52px]">
          Know what every customer means.
        </h1>
        <p className="mt-3 max-w-[60ch] text-[17px] text-ink-soft">
          English, Arabic, Arabizi or all three in one line. GulfMix reads it and tells you how they feel and what it's about.
        </p>

        <form className="mt-8" onSubmit={(e) => { e.preventDefault(); check(); }}>
          <label htmlFor="review" className="sr-only">Customer review</label>
          {result && !busy ? (
            <button
              type="button"
              onClick={() => setResult(null)}
              className="block w-full rounded-2xl border border-line bg-card p-6 text-left hover:border-ink"
              aria-label="Edit review"
            >
              <MarkedText tokens={result.tokens} large />
            </button>
          ) : (
            <textarea
              id="review"
              dir="auto"
              rows={3}
              value={text}
              onChange={(e) => setText(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) check(); }}
              placeholder="el delivery ta2a5ar w el akl bared…"
              className="w-full resize-y rounded-2xl border border-line bg-card p-6 text-[26px] font-light leading-[1.55] placeholder:text-stone/70 focus:border-ink focus:outline-none sm:text-[30px]"
            />
          )}

          <div className="mt-4 flex flex-wrap items-center justify-between gap-4">
            {result ? <ScriptLegend /> : <span className="text-[13px] text-ink-soft">Ctrl + Enter to check</span>}
            <div className="flex gap-2">
              {result && <Button type="button" variant="quiet" onClick={() => { setResult(null); setText(""); }}>Clear</Button>}
              <Button type="submit" disabled={busy || !text.trim()}>{busy ? "Reading…" : "Check review"}</Button>
            </div>
          </div>
        </form>
        <ErrorNote>{error}</ErrorNote>

        {result && (
          <div className="mt-4 rounded-xl bg-well/70 px-4 py-3 text-[14px] text-ink-soft">
            <label className="flex flex-wrap items-center gap-2">
              Translation
              <select
                value={lang}
                onChange={(e) => {
                  setLang(e.target.value); savePref("gulfmix.lang", e.target.value);
                  if (aiEnabled) translate(result.text, e.target.value);
                }}
                aria-label="Translate to"
                className="rounded-full border border-line bg-card px-2.5 py-0.5 text-[13px] text-ink focus:border-ink focus:outline-none"
              >
                {LANGUAGES.map((l) => <option key={l}>{l}</option>)}
              </select>
            </label>
            {english.text ? (
              <p dir="auto" className="mt-1.5 text-[15px] leading-relaxed text-ink">{english.text}</p>
            ) : english.busy ? (
              <p className="mt-1.5">Translating…</p>
            ) : english.error ? (
              <p className="mt-1.5 text-crimson">{english.error}</p>
            ) : aiEnabled ? (
              <button className="mt-1.5 underline underline-offset-2 hover:text-ink" onClick={() => translate(result.text)}>Translate this review</button>
            ) : (
              <p className="mt-1.5">Add the AI key to see translations.</p>
            )}
          </div>
        )}

        {!result && (
          <div className="mt-10">
            <h2 className="text-[15px] font-medium text-ink-soft">Or try one of these</h2>
            <ul className="mt-3 flex flex-wrap gap-2">
              {EXAMPLES.map((ex) => (
                <li key={ex}>
                  <button
                    dir="auto"
                    onClick={() => { setText(ex); check(ex); }}
                    className="rounded-full border border-line bg-card px-4 py-2 text-[15px] hover:border-ink"
                  >
                    {ex}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
      </section>

      <aside aria-live="polite" className="lg:border-l lg:border-line lg:pl-8">
        {result ? (
          <div>
            <p className="text-[15px] text-ink-soft">The customer feels</p>
            <p className={`text-[48px] font-medium leading-none tracking-tight ${s.text}`}>{s.label}</p>
            <p className="mt-2 text-[15px] text-ink-soft">{Math.round(result.confidence * 100)}% sure</p>

            <div className="mt-6 space-y-2">
              <SentimentBar values={result.scores} />
              <div className="flex justify-between text-[12px] text-ink-soft">
                {["negative", "neutral", "positive"].map((k) => (
                  <span key={k}>{SENTIMENT_STYLE[k].label} {Math.round(result.scores[k] * 100)}%</span>
                ))}
              </div>
            </div>

            <dl className="mt-8 grid grid-cols-2 gap-y-4 border-t border-line pt-6 text-[15px]">
              <dt className="text-ink-soft">Written in</dt>
              <dd className="font-medium">{STYLE_LABEL[result.style]}</dd>
              <dt className="text-ink-soft">About</dt>
              <dd className="font-medium capitalize">{result.topic}</dd>
            </dl>

            <div className="mt-8 border-t border-line pt-6">
              <ReplyBox key={result.text} review={result} business={business} />
            </div>
          </div>
        ) : (
          <div className="text-[15px] text-ink-soft">
            <p className="font-medium text-ink">What you'll see here</p>
            <p className="mt-2">How the customer feels, how sure the model is, which language they wrote in, what the review is about, and a reply you can post.</p>
          </div>
        )}
      </aside>
    </div>
  );
}
