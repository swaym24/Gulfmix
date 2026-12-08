import { useState } from "react";
import AiText from "./AiText";
import { api } from "../lib/api";
import { Button } from "./ui";

const EXAMPLES = [
  "How much will we make next year?",
  "What if delivery sales grow 10%?",
  "Which branch is growing fastest?",
  "Which month is usually our quietest?",
];

/** Ask about your own sales. The AI answers only from numbers GulfMix has already calculated. */
export default function AskSales({ currency, aiEnabled }) {
  const [q, setQ] = useState("");
  const [answer, setAnswer] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function ask(question) {
    const text = (question ?? q).trim();
    if (text.length < 3) { setError("Type a question first."); return; }
    setQ(text); setBusy(true); setError(""); setAnswer(null);
    try { setAnswer({ q: text, a: (await api.salesAsk(text, currency)).text }); }
    catch (e) { setError(e.message); } finally { setBusy(false); }
  }

  return (
    <section aria-labelledby="ask-title" className="rounded-2xl border border-line bg-card px-6 py-5">
      <h2 id="ask-title" className="text-[22px] font-semibold">Ask about your sales</h2>
      <p className="mt-1 text-[15px] text-ink-soft">Answers come only from your own sales numbers. Forecasts are estimates.</p>
      {!aiEnabled ? (
        <p className="mt-3 text-[14px] text-ink-soft">This needs the AI key (LLM_API_KEY) in the backend settings.</p>
      ) : (
        <>
          <form onSubmit={(e) => { e.preventDefault(); ask(); }} className="mt-4 flex flex-wrap gap-2">
            <input value={q} onChange={(e) => { setQ(e.target.value); setError(""); }} maxLength={400}
              placeholder="e.g. Will we pass AED 7 million next year?" aria-label="Your question about your sales"
              className="min-w-0 flex-1 rounded-full border border-line bg-paper px-4 py-2 text-[15px] focus:border-ink focus:outline-none" />
            <Button type="submit" disabled={busy}>{busy ? "Thinking…" : "Ask"}</Button>
          </form>
          <div className="mt-3 flex flex-wrap gap-2">
            {EXAMPLES.map((e) => (
              <button key={e} onClick={() => ask(e)} disabled={busy}
                className="rounded-full border border-line px-3 py-1 text-[13px] text-ink-soft hover:border-ink hover:text-ink">{e}</button>
            ))}
          </div>
          {error && <p className="mt-3 text-[14px] text-crimson">{error}</p>}
          {answer && (
            <div className="mt-4 border-l-2 border-sea/60 pl-4">
              <p className="text-[13px] text-ink-soft">{answer.q}</p>
              <AiText text={answer.a} className="mt-1 text-[16px] leading-relaxed" />
            </div>
          )}
        </>
      )}
    </section>
  );
}
