import { useEffect, useMemo, useRef, useState } from "react";
import { api, clearWorkspaceKey, ensureWorkspace, getWorkspaceKey, setWorkspaceKey } from "../lib/api";
import { Button, CopyButton, ErrorNote, SentimentBar } from "../components/ui";
import InstantAnalysis from "../components/InstantAnalysis";
import BatchDetails from "../components/BatchDetails";

const fmtDate = (iso) => new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
const pct = (c) => (c && c.total ? Math.round((c.negative / c.total) * 100) : 0);
const small = "!px-3 !py-1 text-[13px]";
const same = (a, b) => (a || "").trim().toLowerCase() === (b || "").trim().toLowerCase();

/** One sentence comparing me with the competitor that's doing worst or best. */
function insight(mine, others) {
  if (!mine || !others.length) return "";
  const worst = [...others].sort((a, b) => pct(b) - pct(a))[0];
  const best = [...others].sort((a, b) => pct(a) - pct(b))[0];
  if (pct(worst) > pct(mine)) {
    const about = worst.top_complaint ? `, mostly about ${worst.top_complaint}` : "";
    return `${worst.owner} gets more complaints than you (${pct(worst)}% negative against your ${pct(mine)}%${about}).`;
  }
  if (pct(best) < pct(mine)) {
    const about = mine.top_complaint ? ` Your biggest complaint is ${mine.top_complaint}.` : "";
    return `${best.owner} gets fewer complaints than you (${pct(best)}% negative against your ${pct(mine)}%).${about}`;
  }
  return `You and your competitors get about the same share of complaints (${pct(mine)}% negative).`;
}

export default function History({ dbAvailable, autoReviews, openBusiness, business, aiEnabled, onCompanyChange }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [picked, setPicked] = useState(null);         // names ticked for the comparison
  const [code, setCode] = useState("");
  const [showCode, setShowCode] = useState(false);
  const [key, setKey] = useState(getWorkspaceKey());
  const [analysing, setAnalysing] = useState({});      // search id -> analysis panel open
  const [viewing, setViewing] = useState(null);        // {batch, name, isCompetitor}: every review, shown below the comparison
  const [myInput, setMyInput] = useState("");
  const [autoOpen, setAutoOpen] = useState("");        // open the analysis for this business after adding it
  const viewRef = useRef(null);
  const show = (batch, name, isCompetitor) => {
    setViewing({ batch, name, isCompetitor });
    setTimeout(() => viewRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 50);
  };

  const load = () => {
    if (!getWorkspaceKey()) { setData({ uploads: [], searches: [], compare: [], topics: [], business: "" }); return; }
    api.history().then((d) => {
      setData(d);
      if (autoOpen) {
        const s = d.searches.find((x) => same(x.name, autoOpen));
        if (s) setAnalysing((a) => ({ ...a, [s.id]: true }));
        setAutoOpen("");
      }
    }).catch((e) => setError(e.message));
  };
  useEffect(() => { if (dbAvailable) load(); }, [dbAvailable, key]);
  useEffect(() => { if (autoOpen) load(); }, [autoOpen]);   // eslint-disable-line react-hooks/exhaustive-deps

  const myName = business || data?.business || "";
  const fixedName = !!business;           // set in company setup: not changed from here
  // stats per business name; my business is owner "" or the name I marked as mine
  const stats = useMemo(() => {
    const m = {};
    for (const c of data?.compare || []) {
      const k = !c.owner || same(c.owner, myName) ? "" : c.owner.toLowerCase();
      const prev = m[k];
      m[k] = prev
        ? { ...prev, total: prev.total + c.total, negative: prev.negative + c.negative, neutral: prev.neutral + c.neutral, positive: prev.positive + c.positive }
        : { ...c, owner: k ? c.owner : myName || "Your business" };
    }
    return m;
  }, [data, myName]);

  if (!dbAvailable) {
    return (
      <section className="max-w-3xl">
        <h1 className="text-[40px] font-semibold leading-[1.02] sm:text-[52px]">Competitors</h1>
        <p className="mt-3 text-[17px] text-ink-soft">Competitors need the database. Check that the backend is running and DATABASE_URL is set, then refresh.</p>
      </section>
    );
  }
  if (!data) return <p className="text-[17px] text-ink-soft">Loading your history…</p>;

  const searches = data.searches || [];
  const mine = stats[""];
  const competitors = Object.entries(stats).filter(([k]) => k).map(([, v]) => v);
  const chosen = picked === null ? competitors : competitors.filter((c) => picked.includes(c.owner.toLowerCase()));
  const toggle = (name) => {
    const all = picked === null ? competitors.map((c) => c.owner.toLowerCase()) : picked;
    const k = name.toLowerCase();
    setPicked(all.includes(k) ? all.filter((x) => x !== k) : [...all, k]);
  };
  const isPicked = (name) => picked === null || picked.includes(name.toLowerCase());

  async function markMine(name) {
    try {
      const saved = await api.patchCompany({ name: same(name, myName) ? "" : name });
      onCompanyChange?.(saved); load();
    } catch (e) { setError(e.message); }
  }
  async function removeSearch(id) {
    try { await api.deleteSearch(id); load(); } catch (e) { setError(e.message); }
  }
  async function removeUpload(id) {
    if (!window.confirm("Delete this saved upload and its reviews? This can't be undone.")) return;
    try { await api.deleteHistory(id); load(); } catch (e) { setError(e.message); }
  }
  async function open(u) {
    try {
      const b = await api.historyItem(u.id);
      const comp = !!u.owner && !same(u.owner, myName);
      show(b, comp ? u.owner : myName || "Your business", comp);
    } catch (e) { setError(e.message); }
  }
  async function addMine() {
    const name = myInput.trim();
    if (!name) return;
    try {
      await ensureWorkspace();
      onCompanyChange?.(await api.patchCompany({ name }));
      await api.addSearch(name, "");
      setMyInput(""); setAutoOpen(name);
    } catch (e) { setError(e.message); }
  }
  async function join() {
    setError("");
    const previous = getWorkspaceKey();
    setWorkspaceKey(code.trim());
    try { await api.getWorkspace(); setKey(code.trim()); setCode(""); }
    catch (e) { if (previous) setWorkspaceKey(previous); else clearWorkspaceKey(); setError(e.message); }
  }
  function forget() {
    if (!window.confirm("Remove your history from this browser? It stays saved, and your code opens it again.")) return;
    clearWorkspaceKey(); setKey(""); setData(null); setPicked(null);
  }

  const empty = !searches.length && !data.uploads.length;
  const tableRows = [mine && { ...mine, you: true }, ...chosen].filter(Boolean);

  return (
    <div>
      <section className="max-w-3xl">
        <h1 className="text-[40px] font-semibold leading-[1.02] sm:text-[52px]">Competitors</h1>
        <p className="mt-3 max-w-[60ch] text-[17px] text-ink-soft">
          Businesses you looked up and reviews you saved. Tick businesses to compare them with yours.
        </p>
      </section>
      <ErrorNote>{error}</ErrorNote>

      {empty && (
        <p className="mt-8 max-w-[60ch] rounded-2xl border border-line bg-card px-6 py-5 text-[16px] text-ink-soft">
          Nothing here yet. Search a business with the search box at the top. Competitors you look up and analyse appear here.
        </p>
      )}

      {searches.length > 0 && (
        <section aria-labelledby="searched-title" className="mt-12">
          <h2 id="searched-title" className="text-[26px] font-semibold">Businesses you looked up</h2>
          <ul className="mt-4 divide-y divide-line border-y border-line">
            {searches.map((s) => {
              const isMine = same(s.name, myName);
              const st = isMine ? mine : stats[s.name.toLowerCase()];
              return (
                <li key={s.id} className="grid items-center gap-x-4 gap-y-2 py-4 md:grid-cols-[28px_minmax(0,1.3fr)_minmax(0,1fr)_400px]">
                  {!isMine && st ? (
                    <input type="checkbox" checked={isPicked(s.name)} onChange={() => toggle(s.name)}
                      aria-label={`Compare ${s.name}`} className="h-4 w-4 accent-[var(--color-sea)]" />
                  ) : <span aria-hidden />}
                  <div className="min-w-0">
                    <p className="text-[17px] font-medium">
                      {s.name}
                      {isMine && <span className="ml-2 rounded-full bg-tide px-2 py-0.5 align-middle text-[12px] font-normal">Your business</span>}
                    </p>
                    <p className="truncate text-[13px] text-ink-soft">{[s.address, `searched ${fmtDate(s.created_at)}`].filter(Boolean).join(", ")}</p>
                  </div>
                  <div className="min-w-0 text-[14px]">
                    {st ? (
                      <>
                        <SentimentBar values={st} />
                        <p className="mt-1 text-ink-soft">
                          {st.total} reviews, {pct(st)}% negative{st.top_complaint ? `, most complaints about ${st.top_complaint}` : ""}
                        </p>
                      </>
                    ) : <p className="text-ink-soft">Not analysed yet</p>}
                  </div>
                  <div className="flex flex-wrap gap-2 md:justify-end">
                    <Button variant={st ? "quiet" : "primary"} className={small} aria-expanded={!!analysing[s.id]}
                      onClick={() => setAnalysing((a) => ({ ...a, [s.id]: !a[s.id] }))}>{analysing[s.id] ? "Close" : st ? "Analyse again" : "Analyse"}</Button>
                    <Button variant="quiet" className={small} onClick={() => openBusiness(s.name)}>Details</Button>
                    {!fixedName && <Button variant="quiet" className={small} onClick={() => markMine(s.name)}>{isMine ? "Not mine" : "This is mine"}</Button>}
                    <Button variant="quiet" className={small} onClick={() => removeSearch(s.id)} aria-label={`Remove ${s.name} from history`}>Remove</Button>
                  </div>
                  {analysing[s.id] && (
                    <div className="md:col-span-4 md:pl-[44px]">
                      <InstantAnalysis name={s.name} address={s.address} mine={isMine} autoReviews={autoReviews}
                        dbAvailable={dbAvailable} onSaved={load} onOpenAll={(b) => show(b, s.name, !isMine)} />
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        </section>
      )}

      {(mine || competitors.length > 0) && (
        <section aria-labelledby="compare-title" className="mt-14">
          <h2 id="compare-title" className="text-[26px] font-semibold">You vs competitors</h2>
          {mine && chosen.length > 0 && <p className="mt-1 max-w-[70ch] text-[16px]">{insight(mine, chosen)}</p>}
          {!mine && (
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <label htmlFor="my-business" className="text-[15px] text-ink-soft">Add your own business to compare:</label>
              <input id="my-business" value={myInput} onChange={(e) => setMyInput(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && addMine()} placeholder="Your business name"
                className="w-56 rounded-full border border-line bg-card px-4 py-1.5 text-[15px] focus:border-ink focus:outline-none" />
              <Button className={small} onClick={addMine} disabled={!myInput.trim()}>Add and analyse</Button>
            </div>
          )}
          <div className="mt-4 overflow-x-auto">
            <table className="w-full min-w-[560px] text-left text-[15px]">
              <thead className="text-[13px] text-ink-soft">
                <tr className="border-b border-line">
                  <th className="py-2 pr-4 font-normal">Business</th>
                  <th className="py-2 pr-4 font-normal">Reviews</th>
                  <th className="w-[34%] py-2 pr-4 font-normal">How customers feel</th>
                  <th className="py-2 pr-4 text-right font-normal">Negative</th>
                  <th className="py-2 font-normal">Most complaints about</th>
                </tr>
              </thead>
              <tbody>
                {tableRows.map((c) => (
                  <tr key={c.owner} className="border-b border-line">
                    <td className={`py-3 pr-4 ${c.you ? "font-semibold" : ""}`}>{c.you ? `${c.owner} (you)` : c.owner}</td>
                    <td className="py-3 pr-4 tabular-nums">{c.total}</td>
                    <td className="py-3 pr-4"><SentimentBar values={c} /></td>
                    <td className="py-3 pr-4 text-right tabular-nums">{pct(c)}%</td>
                    <td className="py-3 capitalize">{c.top_complaint || "Nothing stands out"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {viewing && (
        <section ref={viewRef} aria-labelledby="viewing-title" className="mt-14 scroll-mt-6 rounded-2xl border border-line bg-card px-6 py-6 sm:px-8">
          <div className="flex flex-wrap items-baseline justify-between gap-3">
            <h2 id="viewing-title" className="text-[30px] font-semibold">{viewing.name}: every review</h2>
            <Button variant="quiet" className={small} onClick={() => setViewing(null)}>Close</Button>
          </div>
          <p className="mt-1 text-[15px] text-ink-soft">
            {viewing.batch.total} reviews, {Math.round((viewing.batch.sentiment_counts.negative / viewing.batch.total) * 100)}% negative
            {viewing.isCompetitor ? ". Read-only: these are another business's customers." : "."}
          </p>
          <div className="mt-8">
            <BatchDetails batch={viewing.batch} business={business} aiEnabled={aiEnabled} isCompetitor={viewing.isCompetitor} />
          </div>
        </section>
      )}

      {data.topics?.length > 0 && (
        <section aria-labelledby="topics-title" className="mt-14 max-w-3xl">
          <h2 id="topics-title" className="text-[26px] font-semibold">Your reviews by topic</h2>
          <p className="mt-1 text-[15px] text-ink-soft">All of your own saved reviews together.</p>
          <ul className="mt-5 space-y-4">
            {data.topics.map((t) => (
              <li key={t.topic} className="grid grid-cols-[110px_minmax(0,1fr)_40px] items-center gap-4">
                <span className="text-[15px] font-medium capitalize">{t.topic}</span>
                <SentimentBar values={t} height="h-3" />
                <span className="text-right text-[14px] tabular-nums text-ink-soft">{t.negative + t.neutral + t.positive}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {data.uploads.length > 0 && (
        <section aria-labelledby="uploads-title" className="mt-14">
          <h2 id="uploads-title" className="text-[26px] font-semibold">Saved uploads</h2>
          <ul className="mt-4 divide-y divide-line border-y border-line">
            {data.uploads.map((u) => (
              <li key={u.id} className="grid items-center gap-3 py-3 sm:grid-cols-[minmax(0,1fr)_180px_auto]">
                <div className="min-w-0">
                  <p className="truncate text-[15px] font-medium">{u.label || "Reviews"}</p>
                  <p className="text-[13px] text-ink-soft">
                    {u.owner && !same(u.owner, myName) ? `${u.owner}, ` : ""}{fmtDate(u.created_at)}, {u.total} reviews
                  </p>
                </div>
                <SentimentBar values={u} />
                <div className="flex gap-2">
                  <Button variant="quiet" className={small} onClick={() => open(u)}>Open</Button>
                  <Button variant="quiet" className={small} onClick={() => removeUpload(u.id)}>Delete</Button>
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section aria-label="Private code" className="mt-14 text-[14px] text-ink-soft">
        {key ? (
          <div className="flex flex-wrap items-center gap-2">
            <span>Private code, to open this history on another device:</span>
            <code className="rounded-lg bg-tide px-2.5 py-1 text-[13px] text-ink">{showCode ? key : "••••••••••••"}</code>
            <Button variant="quiet" className={small} onClick={() => setShowCode(!showCode)}>{showCode ? "Hide" : "Show"}</Button>
            <CopyButton text={key} />
            <Button variant="quiet" className={small} onClick={forget}>Remove from this browser</Button>
          </div>
        ) : (
          <div className="flex flex-wrap items-center gap-2">
            <span>Your searches on another device? Paste your code:</span>
            <input value={code} onChange={(e) => setCode(e.target.value)} aria-label="Your private code"
              className="w-56 rounded-full border border-line bg-card px-3 py-1 text-ink focus:border-ink focus:outline-none" />
            <Button variant="quiet" className={small} onClick={join} disabled={!code.trim()}>Open</Button>
          </div>
        )}
      </section>
    </div>
  );
}
