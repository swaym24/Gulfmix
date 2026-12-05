import { useState } from "react";
import { api } from "../lib/api";
import { Button, CopyButton, ErrorNote } from "../components/ui";

/** Renders the AI's plain-text report: lines starting with - or * become bullets, numbered lines become headings. */
function ReportText({ text }) {
  const blocks = [];
  let list = [];
  const flush = () => { if (list.length) { blocks.push({ type: "ul", items: list }); list = []; } };
  text.split("\n").forEach((raw) => {
    const line = raw.replace(/\*\*/g, "").trim();
    if (!line) return flush();
    if (/^[-*•]\s+/.test(line)) list.push(line.replace(/^[-*•]\s+/, ""));
    else { flush(); blocks.push({ type: /^(\d+[.)]|#+)\s*/.test(line) ? "h" : "p", text: line.replace(/^#+\s*/, "") }); }
  });
  flush();
  return (
    <div className="space-y-4 text-[17px] leading-relaxed">
      {blocks.map((b, i) =>
        b.type === "ul" ? (
          <ul key={i} className="list-disc space-y-1.5 pl-6 marker:text-sea">
            {b.items.map((it, j) => <li key={j}>{it}</li>)}
          </ul>
        ) : b.type === "h" ? (
          <h3 key={i} className="pt-2 text-[19px] font-semibold">{b.text}</h3>
        ) : (
          <p key={i}>{b.text}</p>
        )
      )}
    </div>
  );
}

export default function Report({ batch, business, goToReviews }) {
  const [report, setReport] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function write() {
    setBusy(true); setError("");
    try {
      const reviews = batch.rows.map(({ text, sentiment, topic }) => ({ text, sentiment, topic }));
      setReport((await api.summary({ reviews, business })).summary);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  if (!batch) {
    return (
      <section className="max-w-2xl">
        <h1 className="text-[34px] font-semibold leading-[1.1] tracking-tight sm:text-[44px]">Your weekly report starts with your reviews.</h1>
        <p className="mt-3 text-[17px] text-ink-soft">Upload this week's reviews first. Then GulfMix writes a short report: what went wrong, what customers loved, and what to do next week.</p>
        <Button className="mt-8" onClick={goToReviews}>Upload reviews</Button>
      </section>
    );
  }

  return (
    <section className="max-w-[70ch]">
      <h1 className="text-[34px] font-semibold leading-[1.1] tracking-tight sm:text-[44px]">Weekly report</h1>
      <p className="mt-3 text-[17px] text-ink-soft">
        Based on {batch.total} reviews{business ? ` for ${business}` : ""}. Written by AI from your reviews only; check it before sharing.
      </p>
      {!report && (
        <Button className="mt-8" onClick={write} disabled={busy}>{busy ? "Writing the report…" : "Write the report"}</Button>
      )}
      <ErrorNote>{error}</ErrorNote>
      {report && (
        <article className="mt-8 rounded-2xl border border-line bg-card p-6 sm:p-8">
          <ReportText text={report} />
          <div className="mt-6 flex gap-2 border-t border-line pt-5">
            <CopyButton text={report} />
            <Button variant="quiet" className="!px-3 !py-1.5 text-[13px]" onClick={write} disabled={busy}>
              {busy ? "Rewriting…" : "Write it again"}
            </Button>
          </div>
        </article>
      )}
    </section>
  );
}
