import { useEffect, useRef, useState } from "react";
import { api, ensureWorkspace } from "../lib/api";
import { SENTIMENT_STYLE, STYLE_LABEL } from "../lib/samples";
import { Button, SentimentBar } from "./ui";
import BatchDetails from "./BatchDetails";

function headline(b) {
  const pct = Math.round((b.sentiment_counts.negative / b.total) * 100);
  const worst = [...b.by_topic].sort((x, y) => y.negative - x.negative)[0];
  return `${pct}% of ${b.total} reviews are negative.${worst && worst.negative > 0 ? ` Most complaints are about ${worst.topic}.` : ""}`;
}

/**
 * Fetches a business's latest Google reviews and analyses them right here, with no copy and paste.
 * Falls back to a small paste box when automatic reviews are off or the free searches are used up.
 */
export default function InstantAnalysis({ name, address = "", mine = false, branch = "", autoReviews, dbAvailable, onSaved, onOpenAll, business, aiEnabled }) {
  const [state, setState] = useState(autoReviews ? "loading" : "paste");
  const [batch, setBatch] = useState(null);
  const [error, setError] = useState("");
  const [pasted, setPasted] = useState("");
  const [showAll, setShowAll] = useState(false);
  const [match, setMatch] = useState("ask");     // my own business: "ask" whether Google found the right place, "yes" or "removed"

  async function finish(makeRequest) {
    setState("loading"); setError("");
    try {
      if (dbAvailable) await ensureWorkspace();
      const b = await makeRequest();
      setBatch(b); setState("done");
      if (b.upload_id) onSaved?.();
    } catch (e) { setError(e.message); setState("paste"); }
  }

  const started = useRef("");   // fetch once per business, even if React runs this twice
  useEffect(() => {
    const k = `${name}|${address}`;
    if (!autoReviews || started.current === k) return;
    started.current = k;
    finish(() => api.fetchAndAnalyze(name, address, mine, branch));
  }, [name, address]);   // eslint-disable-line react-hooks/exhaustive-deps

  const analysePasted = () =>
    finish(() => api.analyzeBatch(pasted.split("\n").map((l) => l.trim()).filter(Boolean),
      `${name} (pasted reviews)`, dbAvailable, mine ? "" : name));

  return (
    <div className="rounded-2xl border border-line bg-card px-6 py-5" aria-live="polite">
      {state === "loading" && (
        <p className="text-[16px] text-ink-soft">
          {batch === null && autoReviews ? `Getting ${name}'s latest Google reviews and reading them…` : "Reading the reviews…"}
        </p>
      )}

      {state === "paste" && (
        <div>
          <p className="text-[15px] text-ink-soft">
            {error || `Automatic reviews are off, so paste ${name}'s reviews here. One per line.`}
          </p>
          <textarea
            dir="auto" rows={4} value={pasted} onChange={(e) => setPasted(e.target.value)}
            aria-label={`${name}'s reviews, one per line`}
            className="mt-3 w-full resize-y rounded-xl border border-line bg-paper p-3 text-[15px] leading-relaxed focus:border-ink focus:outline-none"
          />
          <div className="mt-3 flex flex-wrap gap-2">
            <Button disabled={!pasted.trim()} onClick={analysePasted}>Analyse these reviews</Button>
            {autoReviews && <Button variant="quiet" onClick={() => finish(() => api.fetchAndAnalyze(name, address, mine, branch))}>Try fetching again</Button>}
          </div>
        </div>
      )}

      {state === "done" && batch && mine && match === "removed" && (
        <p className="text-[15px] text-ink-soft">
          Removed. To get the right reviews, open <b className="text-ink">Your reviews</b>, click <b className="text-ink">Get your Google reviews</b>,
          and type your business's name exactly as it appears on Google Maps.
        </p>
      )}

      {state === "done" && batch && !(mine && match === "removed") && (
        <div>
          {mine && match === "ask" && batch.place && batch.upload_id && (
            <div className="mb-5 rounded-xl border border-line bg-paper p-4" role="group" aria-label="Check the Google listing">
              <p className="text-[15px]">
                Found on Google: <b>{batch.place.name}</b>{batch.place.address ? `, ${batch.place.address}` : ""}. Is this your business?
              </p>
              <div className="mt-3 flex flex-wrap gap-2">
                <Button className="!px-4 !py-1.5 text-[14px]" onClick={() => setMatch("yes")}>Yes, that's us</Button>
                <Button variant="quiet" className="!px-4 !py-1.5 text-[14px]" onClick={async () => {
                  try { await api.deleteHistory(batch.upload_id); setMatch("removed"); onSaved?.(); } catch (e) { setError(e.message); }
                }}>No, remove these reviews</Button>
              </div>
              {error && <p role="alert" className="mt-2 text-[14px] text-crimson">{error}</p>}
            </div>
          )}
          {batch.place && (
            <p className="text-[14px] text-ink-soft">
              {batch.place.rating ? `${batch.place.rating}★ on Google${batch.place.total_reviews ? ` from ${batch.place.total_reviews} reviews` : ""}. ` : ""}
              Read the newest {batch.total}.
            </p>
          )}
          <p className="mt-1 max-w-[40ch] font-display text-[26px] font-semibold leading-[1.1]">{headline(batch)}</p>
          <div className="mt-4 max-w-xl">
            <SentimentBar values={batch.sentiment_counts} height="h-3" />
            <div className="mt-2 flex flex-wrap gap-x-5 text-[13px]">
              {["negative", "neutral", "positive"].map((k) => (
                <span key={k} className={SENTIMENT_STYLE[k].text}>{SENTIMENT_STYLE[k].label} {batch.sentiment_counts[k]}</span>
              ))}
            </div>
          </div>

          <div className="mt-6 grid gap-8 lg:grid-cols-2">
            <div>
              <h3 className="text-[18px] font-semibold">What reviews are about</h3>
              <ul className="mt-3 space-y-3">
                {batch.by_topic.slice(0, 5).map((t) => (
                  <li key={t.topic} className="grid grid-cols-[90px_minmax(0,1fr)_30px] items-center gap-3 text-[14px]">
                    <span className="capitalize">{t.topic}</span>
                    <SentimentBar values={t} />
                    <span className="text-right tabular-nums text-ink-soft">{t.negative + t.neutral + t.positive}</span>
                  </li>
                ))}
              </ul>
            </div>
            {batch.worst.length > 0 && (
              <div>
                <h3 className="text-[18px] font-semibold">Biggest complaints</h3>
                <ul className="mt-3 space-y-3">
                  {batch.worst.slice(0, 3).map((r, i) => (
                    <li key={i} className="border-l-2 border-crimson/60 pl-3">
                      <p dir="auto" className="text-[15px] leading-relaxed">{r.text.length > 220 ? `${r.text.slice(0, 220)}…` : r.text}</p>
                      <p className="text-[12px] capitalize text-ink-soft">{r.topic}, {STYLE_LABEL[r.style]}</p>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>

          <div className="mt-5 flex flex-wrap items-center gap-3">
            <Button variant="quiet" className="!px-4 !py-1.5 text-[14px]" aria-expanded={onOpenAll ? undefined : showAll}
              onClick={() => (onOpenAll ? onOpenAll(batch) : setShowAll(!showAll))}>{!onOpenAll && showAll ? "Hide every review" : "See every review"}</Button>
            {batch.upload_id && <span className="text-[14px] text-sea">{mine ? "Saved to Your reviews." : "Saved to Insights, Competitors."}</span>}
          </div>
          {!onOpenAll && showAll && (
            <div className="mt-10 border-t border-line pt-10">
              <BatchDetails batch={batch} business={business} aiEnabled={aiEnabled} isCompetitor={!mine} />
            </div>
          )}
        </div>
      )}
    </div>
  );
}
