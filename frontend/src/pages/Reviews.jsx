import { useEffect, useRef, useState } from "react";
import { api, getWorkspaceKey, setWorkspaceKey, loadPref, savePref } from "../lib/api";
import { SAMPLE_REVIEWS, SENTIMENT_STYLE, STYLE_LABEL } from "../lib/samples";
import { Button, ErrorNote, SentimentBar } from "../components/ui";
import ReplyBox from "../components/ReplyBox";
import ImportGuide from "../components/ImportGuide";
import ReviewExplorer from "../components/ReviewExplorer";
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

export default function Reviews({ pasteTick = 0, batch, setBatch, business, aiEnabled, dbAvailable, goToReport }) {
  const [save, setSave] = useState(() => loadPref("gulfmix.save", "1") === "1");
  const [savedTick, setSavedTick] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [dragging, setDragging] = useState(false);
  const [pasting, setPasting] = useState(pasteTick > 0);
  const [pasted, setPasted] = useState("");
  const [english, setEnglish] = useState({});
  const fileRef = useRef(null);

  // English translations for the reviews to answer first
  useEffect(() => {
    if (!batch || !aiEnabled) return;
    const todo = batch.worst.filter((r) => r.style !== "english").map((r) => r.text);
    if (!todo.length) return;
    let cancelled = false;
    api.translate(todo)
      .then(({ translations }) => {
        if (!cancelled) setEnglish(Object.fromEntries(todo.map((t, i) => [t, translations[i]])));
      })
      .catch(() => {});
    return () => { cancelled = true; };
  }, [batch, aiEnabled]);

  async function run(makeRequest) {
    setBusy(true); setError("");
    try {
      const saving = save && dbAvailable;
      if (saving && !getWorkspaceKey()) {          // first save: create a private workspace for this browser
        const ws = await api.createWorkspace(business || "");
        setWorkspaceKey(ws.key);
      }
      setEnglish({});
      const result = await makeRequest(saving);
      setBatch(result);
      setPasting(false);
      if (result.upload_id) setSavedTick((n) => n + 1);
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  const label = (kind) => (business ? `${business} (${kind})` : kind);
  const onFile = (file) => file && run((saving) => api.analyzeCsv(file, saving, ""));
  const analysePasted = () =>
    run((saving) => api.analyzeBatch(pasted.split("\n").map((l) => l.trim()).filter(Boolean), label("pasted reviews"), saving, ""));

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

          <div className="grid gap-12 lg:grid-cols-[minmax(0,1fr)_280px]">
            <section aria-labelledby="topics-title">
              <h2 id="topics-title" className="text-[26px] font-semibold">What reviews are about</h2>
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

          {batch.worst.length > 0 && (
            <section aria-labelledby="worst-title">
              <h2 id="worst-title" className="text-[26px] font-semibold">Reviews to answer first</h2>
              <p className="mt-1 text-[15px] text-ink-soft">The clearest complaints. A quick, kind reply can win these customers back.</p>
              <ul className="mt-6 divide-y divide-line border-y border-line">
                {batch.worst.map((r, i) => (
                  <li key={i} className="grid gap-4 py-5 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
                    <div>
                      <p dir="auto" className="text-[17px] leading-relaxed">{r.text}</p>
                      {english[r.text] && <p className="mt-1 text-[15px] italic text-ink-soft">{english[r.text]}</p>}
                      <p className="mt-1 text-[13px] text-ink-soft capitalize">{r.topic} · {STYLE_LABEL[r.style]}</p>
                    </div>
                    <ReplyBox review={r} business={business} compact />
                  </li>
                ))}
              </ul>
            </section>
          )}

          <ReviewExplorer key={batch.upload_id || batch.total + batch.rows[0]?.text} rows={batch.rows} business={business} aiEnabled={aiEnabled} />
        </div>
      )}
    </div>
  );
}
