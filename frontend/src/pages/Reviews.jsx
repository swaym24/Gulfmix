import { useEffect, useRef, useState } from "react";
import { api, ensureWorkspace, getWorkspaceKey } from "../lib/api";
import { STYLE_LABEL } from "../lib/samples";
import { Button, ErrorNote, SentimentBar } from "../components/ui";
import GoogleLink from "../components/GoogleLink";
import ImportGuide from "../components/ImportGuide";
import ReviewExplorer from "../components/ReviewExplorer";

function downloadTemplate() {
  const csv = "﻿review,date\n\"el service wayed zain\",2026-12-01\n\"the delivery was late\",2026-12-02\n";
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
  Object.assign(document.createElement("a"), { href: url, download: "gulfmix-reviews-template.csv" }).click();
  URL.revokeObjectURL(url);
}

/** Your own company's reviews only: Google plus any other platform you upload, with replied / not replied. */
export default function Reviews({ company, dbAvailable, autoReviews, aiEnabled, go, lookUp, onCompanyChange , isAdmin }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [adding, setAdding] = useState(false);
  const [fetching, setFetching] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const linked = (company?.branches || []).some((b) => b.place);
  async function refresh() {
    setRefreshing(true); setError(""); setNote("");
    try { const r = await api.refreshReviews(); setNote(r.new ? `${r.new} new reviews added.` : "No new reviews since last time."); load(); }
    catch (e) { setError(e.message); } finally { setRefreshing(false); }
  }
  const [branch, setBranch] = useState(company?.branches?.[0]?.name || "");
  const [pasted, setPasted] = useState("");
  const [dragging, setDragging] = useState(false);
  const [tryName, setTryName] = useState("");
  const fileRef = useRef(null);
  const branches = company?.branches || [];

  const [googleBatches, setGoogleBatches] = useState([]);   // Google reviews brought in for my business, so a wrong match can be removed
  const load = () => {
    if (!getWorkspaceKey()) { setData({ total: 0, rows: [] }); return; }
    api.myReviews().then(setData).catch((e) => setError(e.message));
    api.history().then((h) => setGoogleBatches((h.uploads || []).filter((u) => !u.owner && u.label.includes("(Google reviews"))))
      .catch(() => setGoogleBatches([]));
  };
  async function removeBatch(u) {
    setError(""); setNote("");
    try { await api.deleteHistory(u.id); setNote("Removed those Google reviews."); load(); } catch (e) { setError(e.message); }
  }
  useEffect(() => { if (dbAvailable && company?.setup_done) load(); }, [dbAvailable, company?.setup_done]);   // eslint-disable-line react-hooks/exhaustive-deps

  async function save(makeRequest) {
    setBusy(true); setError(""); setNote("");
    try {
      await ensureWorkspace(company?.name || "");
      const r = await makeRequest();
      setNote(`Added ${r.total} reviews.`);
      setPasted(""); setAdding(false); load();
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  const onFile = (file) => file && save(() => api.analyzeCsv(file, true, "", branch));
  const onPaste = () => save(() => api.analyzeBatch(pasted.split("\n").map((l) => l.trim()).filter(Boolean),
    `${company?.name || "My"} reviews (pasted)`, true, "", branch));

  async function checkReview(id, sentiment) {
    setData((d) => ({ ...d, rows: d.rows.map((r) => (r.id === id ? { ...r, sentiment, checked: true } : r)) }));
    try { await api.checkReview(id, sentiment); } catch (e) { setError(e.message); load(); }
  }

  async function markReplied(id, replied) {
    setData((d) => ({ ...d, rows: d.rows.map((r) => (r.id === id ? { ...r, replied } : r)) }));
    try { await api.markReplied(id, replied); } catch (e) { setError(e.message); load(); }
  }

  if (!dbAvailable) return <p className="text-[17px] text-ink-soft">Your reviews need the database. Check that the backend is running.</p>;
  if (!company?.setup_done) {
    return (
      <section className="max-w-3xl">
        <h1 className="text-[40px] font-semibold leading-[1.02] sm:text-[52px]">Your reviews</h1>
        <p className="mt-3 max-w-[60ch] text-[17px] text-ink-soft">
          This page shows only your own company's reviews, so it stays empty until your company is set up.
        </p>
        <Button className="mt-6" onClick={() => go("setup")}>Set up my company</Button>
        <form className="mt-10 border-t border-line pt-6" onSubmit={(e) => { e.preventDefault(); if (tryName.trim().length > 1) lookUp(tryName.trim()); }}>
          <label htmlFor="try-name" className="text-[18px] font-semibold">Just trying GulfMix?</label>
          <p className="mt-1 text-[15px] text-ink-soft">Search your favourite food place and see what its customers say.</p>
          <div className="mt-3 flex flex-wrap gap-2">
            <input id="try-name" value={tryName} onChange={(e) => setTryName(e.target.value)} placeholder="e.g. Chai Spot, or shawarma in Al Barsha"
              className="w-full max-w-sm rounded-full border border-line bg-card px-4 py-2 text-[15px] focus:border-ink focus:outline-none" />
            <Button type="submit" variant="quiet">Search</Button>
          </div>
        </form>
      </section>
    );
  }
  if (!data) return <p className="text-[17px] text-ink-soft">Loading your reviews…</p>;

  const branchPicker = branches.length > 1 && (
    <label className="flex items-center gap-2 text-[14px] text-ink-soft">
      Branch
      <select value={branch} onChange={(e) => setBranch(e.target.value)} className="rounded-full border border-line bg-paper px-3 py-1.5 text-ink">
        {branches.map((b) => <option key={b.name}>{b.name}</option>)}
      </select>
    </label>
  );

  return (
    <div>
      <section className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-[40px] font-semibold leading-[1.02] sm:text-[52px]">Your reviews</h1>
          <p className="mt-2 text-[15px] text-ink-soft">
            {data.total ? `${data.total} reviews of ${company?.name || "your company"}` : "Only your own company's reviews. Competitors are under Insights."}
            {data.replied_counts ? `, ${data.replied_counts.replied} replied` : ""}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {autoReviews && linked && <Button onClick={refresh} disabled={refreshing}>{refreshing ? "Checking Google…" : "Check for new reviews"}</Button>}
          {autoReviews && <Button variant={linked ? "quiet" : "primary"} onClick={() => setFetching(!fetching)} aria-expanded={fetching}>
            {fetching ? "Close" : linked ? "Google listings" : "Get your Google reviews"}</Button>}
          <Button variant="quiet" onClick={() => setAdding(!adding)} aria-expanded={adding}>{adding ? "Close" : "Add reviews from another app"}</Button>
        </div>
      </section>
      <ErrorNote>{error}</ErrorNote>
      {note && <p className="mt-4 text-[15px] text-sea">{note}</p>}

      {googleBatches.length > 0 && (
        <section className="mt-6 rounded-2xl border border-line bg-card px-5 py-4" aria-label="Google reviews brought in">
          <p className="text-[15px] text-ink-soft">Google reviews in this list. If GulfMix found the wrong place, remove them.</p>
          <ul className="mt-2 space-y-2">
            {googleBatches.map((u) => (
              <li key={u.id} className="flex flex-wrap items-center justify-between gap-3 text-[15px]">
                <span>{u.label.replace(/ \(Google reviews.*\)$/, "")}: {u.total} reviews</span>
                <Button variant="quiet" className="!px-4 !py-1.5 text-[14px]" onClick={() => removeBatch(u)}>Remove</Button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {(fetching || (autoReviews && !linked && data.total === 0)) && (
        <section className="mt-6 rounded-2xl border border-line bg-card p-6" aria-label="Google listings">
          <h2 className="text-[20px] font-semibold">Get your Google reviews</h2>
          <p className="mb-4 mt-1 max-w-[65ch] text-[15px] text-ink-soft">
            Find each branch on Google Maps once. Its reviews come in now, and GulfMix adds the newest ones every week by itself.
          </p>
          <GoogleLink company={company} autoReviews={autoReviews} onLinked={async () => { load(); try { onCompanyChange?.(await api.company()); } catch { /* ignore */ } }} />
        </section>
      )}

      {adding && (
        <section
          onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => { e.preventDefault(); setDragging(false); onFile(e.dataTransfer.files[0]); }}
          className={`mt-6 rounded-2xl border-2 border-dashed p-6 ${dragging ? "border-sea bg-sea/5" : "border-line bg-card"}`}
        >
          <div className="flex flex-wrap items-center justify-between gap-4">
            <p className="text-[15px] text-ink-soft">{busy ? "Reading your reviews…" : "Drop a CSV, reviews.json or .txt export here, or"}</p>
            <div className="flex flex-wrap items-center gap-2">
              {branchPicker}
              <input ref={fileRef} type="file" accept=".csv,.json,.txt,text/csv,application/json,text/plain" className="sr-only"
                onChange={(e) => { onFile(e.target.files[0]); e.target.value = ""; }} />
              <Button onClick={() => fileRef.current?.click()} disabled={busy}>Choose file</Button>
              <Button variant="quiet" onClick={downloadTemplate}>Download template</Button>
            </div>
          </div>
          <div className="mt-5 border-t border-line pt-5">
            <label htmlFor="pasted" className="text-[14px] text-ink-soft">Or paste them, one review per line.</label>
            <textarea id="pasted" dir="auto" rows={4} value={pasted} onChange={(e) => setPasted(e.target.value)}
              placeholder={"el service wayed zain\nthe delivery was late"}
              className="mt-2 w-full resize-y rounded-xl border border-line bg-paper p-3 text-[15px] leading-relaxed placeholder:text-stone focus:border-ink focus:outline-none" />
            <Button className="mt-3" disabled={busy || !pasted.trim()} onClick={onPaste}>Add pasted reviews</Button>
          </div>
          <div className="mt-4"><ImportGuide onTemplate={downloadTemplate} /></div>
        </section>
      )}

      {!data.total ? (
        <p className="mt-10 max-w-[60ch] text-[16px] text-ink-soft">
          No reviews yet. {autoReviews ? "Get your latest Google reviews, or add" : "Add"} reviews from Talabat, Deliveroo, booking sites or a spreadsheet.
        </p>
      ) : (
        <div className="mt-10 space-y-14">
          <div className="grid gap-12 lg:grid-cols-[minmax(0,1fr)_280px]">
            <section aria-labelledby="topics-title">
              <h2 id="topics-title" className="text-[26px] font-semibold">What reviews are about</h2>
              <p className="mt-1 text-[15px] text-ink-soft">Each bar shows how people feel about that topic.</p>
              <ul className="mt-6 space-y-4">
                {data.by_topic.map((t) => (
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
                {Object.entries(data.style_counts).sort((a, b) => b[1] - a[1]).map(([style, n]) => (
                  <div key={style} className="flex items-baseline justify-between border-b border-line pb-2">
                    <dt className="text-[15px]">{STYLE_LABEL[style] || style}</dt>
                    <dd className="text-[20px] font-semibold tabular-nums">{Math.round((n / data.total) * 100)}%</dd>
                  </div>
                ))}
              </dl>
            </section>
          </div>
          <ReviewExplorer rows={data.rows} business={company?.name} aiEnabled={aiEnabled} inbox onMarkReplied={markReplied} onCheck={isAdmin ? checkReview : undefined}
            title="Every review" initialReply={data.replied_counts?.not_replied ? "needs" : "all"} />
        </div>
      )}
    </div>
  );
}
