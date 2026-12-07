import { useState } from "react";
import { SENTIMENT_STYLE } from "../lib/samples";

const LABELS = ["negative", "neutral", "positive"];

/** "Right?" under a review: confirm GulfMix's reading or pick the right one. Every answer is used to measure the
 *  model on real reviews, and corrections change the review everywhere (counts, reports, alerts). */
export default function CheckSentiment({ review, onCheck }) {
  const [open, setOpen] = useState(false);
  if (!review.id || !onCheck) return null;
  const pick = (s) => { setOpen(false); onCheck(review.id, s); };

  if (review.checked && !open) {
    return (
      <span className="text-sea">
        Checked
        <button onClick={() => setOpen(true)} className="ml-1.5 text-ink-soft underline underline-offset-4 hover:text-ink">change</button>
      </span>
    );
  }
  if (!open) {
    return (
      <span className="inline-flex items-center gap-2">
        <span>Right?</span>
        <button onClick={() => pick(review.sentiment)} className="underline underline-offset-4 hover:text-ink">Yes</button>
        <button onClick={() => setOpen(true)} className="underline underline-offset-4 hover:text-ink">No, it's…</button>
      </span>
    );
  }
  return (
    <span className="inline-flex flex-wrap items-center gap-2" role="group" aria-label="What is this review really?">
      <span>It's</span>
      {LABELS.map((s) => (
        <button key={s} onClick={() => pick(s)}
          className={`rounded-full border px-2.5 py-0.5 hover:text-ink ${s === review.sentiment ? "border-ink/40 text-ink" : "border-line"}`}>
          {SENTIMENT_STYLE[s].label}
        </button>
      ))}
      <button onClick={() => setOpen(false)} className="text-ink-soft underline underline-offset-4">cancel</button>
    </span>
  );
}
