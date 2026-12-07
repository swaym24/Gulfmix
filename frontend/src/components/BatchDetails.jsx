import { useEffect, useState } from "react";
import ShowInEnglish from "./ShowInEnglish";
import { api } from "../lib/api";
import { STYLE_LABEL } from "../lib/samples";
import { SentimentBar } from "./ui";
import ReplyBox from "./ReplyBox";
import ReviewExplorer from "./ReviewExplorer";

/**
 * The detail view for one set of reviews: topics first, then (for your own business only)
 * the reviews to answer first, then every review with filters, translation and summaries.
 * Competitors' reviews get no reply suggestions: you don't answer another business's customers.
 */
export default function BatchDetails({ batch, business, aiEnabled, isCompetitor = false }) {
  const [english, setEnglish] = useState({});

  useEffect(() => {
    setEnglish({});
    if (isCompetitor || !aiEnabled) return;
    const todo = batch.worst.filter((r) => r.style !== "english").map((r) => r.text);
    if (!todo.length) return;
    let cancelled = false;
    api.translate(todo)
      .then(({ translations }) => { if (!cancelled) setEnglish(Object.fromEntries(todo.map((t, i) => [t, translations[i]]))); })
      .catch(() => {});
    return () => { cancelled = true; };
  }, [batch, aiEnabled, isCompetitor]);

  return (
    <div className="space-y-14">
      <div className="grid gap-12 lg:grid-cols-[minmax(0,1fr)_280px]">
        <section aria-labelledby="topics-title">
          <h2 id="topics-title" className="text-[26px] font-semibold">What reviews are about</h2>
          <p className="mt-1 text-[15px] text-ink-soft">Each bar shows how people feel about that topic.</p>
          <ul className="mt-6 space-y-4">
            {batch.by_topic.map((t) => (
              <li key={t.topic} className="grid grid-cols-[110px_minmax(0,1fr)_40px] items-center gap-4">
                <span className="text-[15px] font-medium capitalize">{t.topic}</span>
                <SentimentBar values={t} height="h-3" />
                <span className="text-right text-[14px] tabular-nums text-ink-soft">{t.negative + t.neutral + t.positive}</span>
              </li>
            ))}
          </ul>
        </section>

        <section aria-labelledby="styles-title">
          <h2 id="styles-title" className="text-[26px] font-semibold">How they write</h2>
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

      {!isCompetitor && batch.worst.length > 0 && (
        <section aria-labelledby="worst-title">
          <h2 id="worst-title" className="text-[26px] font-semibold">Reviews to answer first</h2>
          <p className="mt-1 text-[15px] text-ink-soft">The clearest complaints. A quick, kind reply can win these customers back.</p>
          <ul className="mt-6 divide-y divide-line border-y border-line">
            {batch.worst.map((r, i) => (
              <li key={i} className="grid gap-4 py-5 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
                <div>
                  <p dir="auto" className="text-[17px] leading-relaxed">{r.text}</p>
                  {english[r.text] ? <p className="mt-1 text-[15px] text-ink-soft"><span className="text-ink">In English:</span> {english[r.text]}</p>
                    : <ShowInEnglish text={r.text} style={r.style} />}
                  <p className="mt-1 text-[13px] capitalize text-ink-soft">{r.topic}, {STYLE_LABEL[r.style]}</p>
                </div>
                <ReplyBox review={r} business={business} compact />
              </li>
            ))}
          </ul>
        </section>
      )}

      <ReviewExplorer key={batch.upload_id || batch.total + batch.rows[0]?.text} rows={batch.rows} business={business} aiEnabled={aiEnabled} />
    </div>
  );
}
