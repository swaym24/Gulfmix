import { useState } from "react";
import { api } from "../lib/api";
import { EXAMPLES, SENTIMENT_STYLE, STYLE_LABEL } from "../lib/samples";
import { Button, ErrorNote, MarkedText, ScriptLegend, SentimentBar } from "../components/ui";
import ReplyBox from "../components/ReplyBox";

export default function CheckReview({ business }) {
  const [text, setText] = useState("");
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function check(value = text) {
    if (!value.trim()) return;
    setBusy(true); setError("");
    try {
      setResult(await api.analyze(value));
    } catch (e) {
      setError(e.message); setResult(null);
    } finally {
      setBusy(false);
    }
  }

  const s = result && SENTIMENT_STYLE[result.sentiment];

  return (
    <div className="grid gap-10 lg:grid-cols-[minmax(0,1fr)_320px]">
      <section aria-labelledby="check-title">
        <h1 id="check-title" className="max-w-[18ch] text-[34px] font-semibold leading-[1.1] tracking-tight sm:text-[44px]">
          Paste a review the way your customer wrote it.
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
            <p className={`text-[52px] font-semibold leading-none tracking-tight ${s.text}`}>{s.label}</p>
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
