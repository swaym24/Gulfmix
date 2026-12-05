import { useRef, useState } from "react";
import { api } from "../lib/api";
import { SAMPLE_REVIEWS, SENTIMENT_STYLE, STYLE_LABEL } from "../lib/samples";
import { Button, ErrorNote, SentimentBar } from "../components/ui";
import ReplyBox from "../components/ReplyBox";

function headline(batch) {
  const neg = batch.sentiment_counts.negative;
  const pct = Math.round((neg / batch.total) * 100);
  const worstTopic = [...batch.by_topic].sort((a, b) => b.negative - a.negative)[0];
  const about = worstTopic && worstTopic.negative > 0 ? ` Most complaints are about ${worstTopic.topic}.` : "";
  return `${pct}% of ${batch.total} reviews are negative.${about}`;
}

function downloadCsv(rows) {
  const esc = (v) => `"${String(v).replace(/"/g, '""')}"`;
  const lines = [["text", "sentiment", "confidence", "style", "topic"].join(",")]
    .concat(rows.map((r) => [r.text, r.sentiment, r.confidence, r.style, r.topic].map(esc).join(",")));
  const url = URL.createObjectURL(new Blob(["﻿" + lines.join("\n")], { type: "text/csv" }));
  const a = Object.assign(document.createElement("a"), { href: url, download: "gulfmix-results.csv" });
  a.click(); URL.revokeObjectURL(url);
}

export default function Reviews({ batch, setBatch, business, goToReport }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [dragging, setDragging] = useState(false);
  const fileRef = useRef(null);

  async function run(promise) {
    setBusy(true); setError("");
    try { setBatch(await promise); } catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  const onFile = (file) => file && run(api.analyzeCsv(file));

  return (
    <div>
      {!batch && (
        <section className="max-w-3xl">
          <h1 className="text-[34px] font-semibold leading-[1.1] tracking-tight sm:text-[44px]">
            See what all your customers are saying.
          </h1>
          <p className="mt-3 max-w-[60ch] text-[17px] text-ink-soft">
            Upload a CSV of reviews from Google, Talabat, Instagram or anywhere else. It needs one column called <code className="rounded bg-tide px-1.5">text</code> or <code className="rounded bg-tide px-1.5">review</code>.
          </p>
        </section>
      )}

      <div
        onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => { e.preventDefault(); setDragging(false); onFile(e.dataTransfer.files[0]); }}
        className={`mt-8 flex flex-wrap items-center justify-between gap-4 rounded-2xl border-2 border-dashed p-6 transition-colors ${dragging ? "border-sea bg-sea/5" : "border-line bg-card"}`}
      >
        <p className="text-[15px] text-ink-soft">
          {busy ? "Reading your reviews…" : batch ? "Drop another file to replace these results." : "Drop a CSV file here, or"}
        </p>
        <div className="flex flex-wrap gap-2">
          <input ref={fileRef} type="file" accept=".csv,text/csv" className="sr-only" onChange={(e) => onFile(e.target.files[0])} />
          <Button onClick={() => fileRef.current?.click()} disabled={busy}>Choose CSV file</Button>
          <Button variant="quiet" onClick={() => run(api.analyzeBatch(SAMPLE_REVIEWS))} disabled={busy}>Use sample reviews</Button>
        </div>
      </div>
      <ErrorNote>{error}</ErrorNote>

      {batch && (
        <div className="mt-12 space-y-14">
          <section>
            <h1 className="max-w-[24ch] text-[34px] font-semibold leading-[1.15] tracking-tight sm:text-[42px]">{headline(batch)}</h1>
            <div className="mt-6 max-w-3xl">
              <SentimentBar values={batch.sentiment_counts} height="h-4" />
              <div className="mt-2 flex flex-wrap gap-x-6 text-[14px]">
                {["negative", "neutral", "positive"].map((k) => (
                  <span key={k} className={SENTIMENT_STYLE[k].text}>
                    {SENTIMENT_STYLE[k].label} {batch.sentiment_counts[k]}
                  </span>
                ))}
              </div>
            </div>
            <div className="mt-6 flex flex-wrap gap-3">
              <Button onClick={goToReport}>Write the weekly report</Button>
              <Button variant="quiet" onClick={() => downloadCsv(batch.rows)}>Download results</Button>
            </div>
          </section>

          <div className="grid gap-12 lg:grid-cols-[minmax(0,1fr)_280px]">
            <section aria-labelledby="topics-title">
              <h2 id="topics-title" className="text-[22px] font-semibold">What reviews are about</h2>
              <p className="mt-1 text-[15px] text-ink-soft">Each bar shows how people feel about that topic.</p>
              <ul className="mt-6 space-y-4">
                {batch.by_topic.map((t) => {
                  const n = t.negative + t.neutral + t.positive;
                  return (
                    <li key={t.topic} className="grid grid-cols-[110px_minmax(0,1fr)_40px] items-center gap-4">
                      <span className="text-[15px] font-medium capitalize">{t.topic}</span>
                      <SentimentBar values={t} height="h-3" />
                      <span className="text-right text-[14px] tabular-nums text-ink-soft">{n}</span>
                    </li>
                  );
                })}
              </ul>
            </section>

            <section aria-labelledby="styles-title">
              <h2 id="styles-title" className="text-[22px] font-semibold">How they write</h2>
              <dl className="mt-6 space-y-3">
                {Object.entries(batch.style_counts).sort((a, b) => b[1] - a[1]).map(([style, n]) => (
                  <div key={style} className="flex items-baseline justify-between border-b border-line pb-2">
                    <dt className="text-[15px]">{STYLE_LABEL[style] || style}</dt>
                    <dd className="text-[20px] font-semibold tabular-nums">{Math.round((n / batch.total) * 100)}%</dd>
                  </div>
                ))}
              </dl>
            </section>
          </div>

          {batch.worst.length > 0 && (
            <section aria-labelledby="worst-title">
              <h2 id="worst-title" className="text-[22px] font-semibold">Reviews to answer first</h2>
              <p className="mt-1 text-[15px] text-ink-soft">The clearest complaints. A quick, kind reply can win these customers back.</p>
              <ul className="mt-6 divide-y divide-line border-y border-line">
                {batch.worst.map((r, i) => (
                  <li key={i} className="grid gap-4 py-5 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
                    <div>
                      <p dir="auto" className="text-[17px] leading-relaxed">{r.text}</p>
                      <p className="mt-1 text-[13px] text-ink-soft capitalize">{r.topic} · {STYLE_LABEL[r.style]}</p>
                    </div>
                    <ReplyBox review={r} business={business} compact />
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>
      )}
    </div>
  );
}
