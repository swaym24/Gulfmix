import { useEffect, useRef, useState } from "react";
import { api, ensureWorkspace, loadPref, savePref } from "../lib/api";
import { SAMPLE_REVIEWS, SENTIMENT_STYLE, STYLE_LABEL } from "../lib/samples";
import { Button, ErrorNote, SentimentBar } from "../components/ui";
import ImportGuide from "../components/ImportGuide";
import BatchDetails from "../components/BatchDetails";
import SavedUploads from "../components/SavedUploads";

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

function downloadTemplate() {
  const csv = "\ufeffreview,date,rating\n\"el service wayed zain\",2026-12-01,5\n\"the delivery was late\",2026-12-02,2\n";
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
  const a = Object.assign(document.createElement("a"), { href: url, download: "gulfmix-template.csv" });
  a.click(); URL.revokeObjectURL(url);
}

export default function Reviews({ openPaste = false, reviewsFor = "", clearReviewsFor = () => {}, batch, setBatch, business, aiEnabled, dbAvailable, goToReport }) {
  const [save, setSave] = useState(() => loadPref("gulfmix.save", "1") === "1");
  const [savedTick, setSavedTick] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [dragging, setDragging] = useState(false);
  const [pasting, setPasting] = useState(openPaste);
  useEffect(() => { if (openPaste) setPasting(true); }, [openPaste, reviewsFor]);
  const [pasted, setPasted] = useState("");
  const fileRef = useRef(null);


  async function run(makeRequest) {
    setBusy(true); setError("");
    try {
      const saving = save && dbAvailable;
      if (saving) await ensureWorkspace(business || "");   // first save: create a private workspace for this browser
      const result = await makeRequest(saving);
      setBatch(result);
      setPasting(false);
      if (result.upload_id) setSavedTick((n) => n + 1);
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  const who = reviewsFor || business;
  const label = (kind) => (who ? `${who} (${kind})` : kind);
  const onFile = (file) => file && run((saving) => api.analyzeCsv(file, saving, reviewsFor));
  const analysePasted = () =>
    run((saving) => api.analyzeBatch(pasted.split("\n").map((l) => l.trim()).filter(Boolean), label("pasted reviews"), saving, reviewsFor));

  return (
    <div>
      {!batch && (
        <section className="max-w-3xl">
          <h1 className="text-[40px] font-semibold leading-[1.02] sm:text-[52px]">
            See what all your customers are saying.
          </h1>
          <p className="mt-3 max-w-[60ch] text-[17px] text-ink-soft">
            Upload reviews from Google, a delivery app or a spreadsheet, or paste them in.
          </p>
        </section>
      )}

      {reviewsFor && (
        <p className={`${batch ? "" : "mt-6"} mb-3 text-[15px] text-ink-soft`}>
          These reviews are for <span className="font-medium text-ink">{reviewsFor}</span> and will be saved under that name.{" "}
          <button onClick={clearReviewsFor} className="underline underline-offset-4 hover:text-ink">They're my business's reviews</button>
        </p>
      )}

      <div
        onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => { e.preventDefault(); setDragging(false); onFile(e.dataTransfer.files[0]); }}
        className={`${batch ? "" : "mt-8"} rounded-2xl border-2 border-dashed p-6 transition-colors ${dragging ? "border-sea bg-sea/5" : "border-line bg-card"}`}
      >
        <div className="flex flex-wrap items-center justify-between gap-4">
          <p className="text-[15px] text-ink-soft">
            {busy ? "Reading your reviews…" : batch ? "Drop another file to replace these results." : "Drop a CSV, reviews.json or .txt file here, or"}
          </p>
          <div className="flex flex-wrap gap-2">
            <input ref={fileRef} type="file" accept=".csv,.json,.txt,text/csv,application/json,text/plain" className="sr-only" onChange={(e) => { onFile(e.target.files[0]); e.target.value = ""; }} />
            <Button onClick={() => fileRef.current?.click()} disabled={busy}>Choose file</Button>
            <Button variant="quiet" onClick={() => setPasting(!pasting)} aria-expanded={pasting} disabled={busy}>Paste reviews</Button>
            <Button variant="quiet" onClick={() => run(() => api.analyzeBatch(SAMPLE_REVIEWS, "Sample reviews", false))} disabled={busy}>Use sample reviews</Button>
          </div>
        </div>
        {pasting && (
          <div className="mt-5 border-t border-line pt-5">
            <label htmlFor="pasted" className="text-[14px] text-ink-soft">One review per line.</label>
            <textarea
              id="pasted"
              dir="auto"
              rows={4}
              autoFocus
              value={pasted}
              onChange={(e) => setPasted(e.target.value)}
              placeholder={"el service wayed zain\nthe delivery was late\nالأكل بارد"}
              className="mt-2 w-full resize-y rounded-xl border border-line bg-paper p-3 text-[15px] leading-relaxed placeholder:text-stone focus:border-ink focus:outline-none"
            />
            <Button className="mt-3" disabled={busy || !pasted.trim()} onClick={analysePasted}>Analyse pasted reviews</Button>
          </div>
        )}
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-x-6 gap-y-2">
        <ImportGuide onTemplate={downloadTemplate} />
        {dbAvailable && (
          <label className="flex cursor-pointer items-center gap-2 text-[14px] text-ink-soft">
            <input
              type="checkbox"
              checked={save}
              onChange={(e) => { setSave(e.target.checked); savePref("gulfmix.save", e.target.checked ? "1" : "0"); }}
              className="h-4 w-4 accent-[#6fae98]"
            />
            Save my results
          </label>
        )}
        {dbAvailable && <SavedUploads refreshKey={savedTick} openBatch={setBatch} />}
      </div>
      <ErrorNote>{error}</ErrorNote>

      {batch && (
        <div className="mt-12 space-y-14">
          <section>
            {batch.created_at && (
              <p className="mb-2 text-[15px] text-ink-soft">
                Saved upload: {batch.label}, {new Date(batch.created_at).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })}
              </p>
            )}
            {batch.owner && <p className="mb-2 text-[15px] text-ink-soft">Competitor: {batch.owner}</p>}
            <h1 className="max-w-[24ch] text-[40px] font-semibold leading-[1.05] sm:text-[50px]">{headline(batch)}</h1>
            {batch.upload_id && !batch.created_at && <p className="mt-3 text-[15px] text-sea">Saved. Open it again any time from Saved uploads.</p>}
            {batch.save_error && <p className="mt-3 text-[14px] text-crimson">{batch.save_error}</p>}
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

          <BatchDetails batch={batch} business={business} aiEnabled={aiEnabled} isCompetitor={!!batch.owner} />
        </div>
      )}
    </div>
  );
}
