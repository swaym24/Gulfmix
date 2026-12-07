import { useMemo, useState } from "react";
import ShowInEnglish from "./ShowInEnglish";
import CheckSentiment from "./CheckSentiment";
import { api, loadPref, savePref } from "../lib/api";
import { SENTIMENT_STYLE, STYLE_LABEL } from "../lib/samples";
import { Button, ErrorNote } from "./ui";
import ReplyBox from "./ReplyBox";

export const LANGUAGES = ["English", "Arabic", "Hindi", "Urdu", "Marathi", "Malayalam", "Tamil", "Bengali", "Tagalog", "Russian", "French"];
const PAGE = 50;

function Pill({ active, onClick, children }) {
  return (
    <button
      onClick={onClick}
      aria-pressed={active}
      className={`rounded-full px-3.5 py-1.5 text-[14px] transition-colors ${active ? "bg-ink text-paper" : "border border-line bg-card text-ink-soft hover:text-ink"}`}
    >
      {children}
    </button>
  );
}

const fmtDay = (d) => new Date(d + "T00:00:00").toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });

/**
 * Every review, with filters, translation and an AI summary of what's shown.
 * inbox = your own company's reviews: dates, branches, replied / not replied, reply suggestions.
 */
export default function ReviewExplorer({ rows, business, aiEnabled, inbox = false, onMarkReplied, onCheck, title = "Every review",
                                         initialReply = "all" }) {
  const [reply, setReply] = useState(initialReply);    // all, needs, not, done
  const [branch, setBranch] = useState("all");
  const [sentiment, setSentiment] = useState("all");
  const [topic, setTopic] = useState("all");
  const [style, setStyle] = useState("all");
  const [query, setQuery] = useState("");
  const [shown, setShown] = useState(PAGE);
  const [lang, setLang] = useState(() => loadPref("gulfmix.lang", "English"));
  const [translations, setTranslations] = useState({});   // `${lang}|${text}` -> translation
  const [busy, setBusy] = useState("");
  const [summary, setSummary] = useState("");
  const [error, setError] = useState("");

  const counts = useMemo(() => rows.reduce((a, r) => ({ ...a, [r.sentiment]: (a[r.sentiment] || 0) + 1 }), {}), [rows]);
  const topics = useMemo(() => [...new Set(rows.map((r) => r.topic))].sort(), [rows]);
  const styles = useMemo(() => [...new Set(rows.map((r) => r.style))].sort(), [rows]);
  const branches = useMemo(() => [...new Set(rows.map((r) => r.branch).filter(Boolean))].sort(), [rows]);
  const needs = (r) => r.sentiment === "negative" && r.replied === false;
  const replyCounts = useMemo(() => ({
    needs: rows.filter(needs).length, not: rows.filter((r) => r.replied === false).length,
    done: rows.filter((r) => r.replied === true).length,
  }), [rows]);

  const filtered = useMemo(() => rows.filter((r) =>
    (reply === "all" || (reply === "needs" && needs(r)) || (reply === "not" && r.replied === false) || (reply === "done" && r.replied === true)) &&
    (branch === "all" || r.branch === branch) &&
    (sentiment === "all" || r.sentiment === sentiment) &&
    (topic === "all" || r.topic === topic) &&
    (style === "all" || r.style === style) &&
    (!query.trim() || r.text.toLowerCase().includes(query.trim().toLowerCase()))
  ), [rows, reply, branch, sentiment, topic, style, query]);

  const topTopic = useMemo(() => {
    const c = {};
    filtered.forEach((r) => { c[r.topic] = (c[r.topic] || 0) + 1; });
    return Object.entries(c).sort((a, b) => b[1] - a[1])[0];
  }, [filtered]);

  const visible = filtered.slice(0, shown);
  const key = (t) => `${lang}|${t}`;

  async function translateVisible() {
    const todo = visible.map((r) => r.text).filter((t) => !translations[key(t)]).slice(0, PAGE);
    if (!todo.length) return;
    setBusy("translate"); setError("");
    try {
      const { translations: out, rough } = await api.translate(todo, lang);
      setTranslations((prev) => ({ ...prev, ...Object.fromEntries(todo.map((t, i) => [key(t), rough ? { rough: out[i] } : out[i]])) }));
    } catch (e) { setError(e.message); } finally { setBusy(""); }
  }

  async function summarise() {
    setBusy("summary"); setError(""); setSummary("");
    try {
      const reviews = filtered.slice(0, 150).map(({ text, sentiment: s, topic: t }) => ({ text, sentiment: s, topic: t }));
      setSummary((await api.summary({ reviews, business })).summary);
    } catch (e) { setError(e.message); } finally { setBusy(""); }
  }

  const reset = (fn) => (v) => { fn(v); setShown(PAGE); setSummary(""); };
  const describe = sentiment === "all" ? "" : `${SENTIMENT_STYLE[sentiment].label.toLowerCase()} `;

  return (
    <section aria-labelledby="explore-title">
      <h2 id="explore-title" className="text-[26px] font-semibold">{title}</h2>
      <p className="mt-1 text-[15px] text-ink-soft">Filter by feeling, topic or language, translate them, or get a summary of just these.</p>

      {inbox && (
        <div className="mt-6 flex flex-wrap items-center gap-2" role="group" aria-label="Filter by reply">
          <Pill active={reply === "all"} onClick={() => reset(setReply)("all")}>All</Pill>
          <Pill active={reply === "needs"} onClick={() => reset(setReply)("needs")}>Needs a reply {replyCounts.needs}</Pill>
          <Pill active={reply === "not"} onClick={() => reset(setReply)("not")}>Not replied {replyCounts.not}</Pill>
          <Pill active={reply === "done"} onClick={() => reset(setReply)("done")}>Replied {replyCounts.done}</Pill>
        </div>
      )}

      <div className={`${inbox ? "mt-3" : "mt-6"} flex flex-wrap items-center gap-2`} role="group" aria-label="Filter by feeling">
        <Pill active={sentiment === "all"} onClick={() => reset(setSentiment)("all")}>All {rows.length}</Pill>
        {["negative", "neutral", "positive"].map((s) => (
          <Pill key={s} active={sentiment === s} onClick={() => reset(setSentiment)(s)}>
            <span className={`mr-1.5 inline-block h-2 w-2 rounded-full ${SENTIMENT_STYLE[s].bg}`} aria-hidden />
            {SENTIMENT_STYLE[s].label} {counts[s] || 0}
          </Pill>
        ))}
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-3 text-[14px]">
        {branches.length > 1 && (
          <label className="flex items-center gap-2 text-ink-soft">
            Branch
            <select value={branch} onChange={(e) => reset(setBranch)(e.target.value)} className="rounded-full border border-line bg-card px-3 py-1.5 text-ink">
              <option value="all">All branches</option>
              {branches.map((b) => <option key={b}>{b}</option>)}
            </select>
          </label>
        )}
        <label className="flex items-center gap-2 text-ink-soft">
          Topic
          <select value={topic} onChange={(e) => reset(setTopic)(e.target.value)} className="rounded-full border border-line bg-card px-3 py-1.5 capitalize text-ink">
            <option value="all">All topics</option>
            {topics.map((t) => <option key={t} value={t}>{t}</option>)}
          </select>
        </label>
        <label className="flex items-center gap-2 text-ink-soft">
          Written in
          <select value={style} onChange={(e) => reset(setStyle)(e.target.value)} className="rounded-full border border-line bg-card px-3 py-1.5 text-ink">
            <option value="all">Any language</option>
            {styles.map((s) => <option key={s} value={s}>{STYLE_LABEL[s] || s}</option>)}
          </select>
        </label>
        <input
          value={query}
          onChange={(e) => reset(setQuery)(e.target.value)}
          placeholder="Search words, e.g. delivery or bared"
          aria-label="Search these reviews"
          className="w-64 rounded-full border border-line bg-card px-4 py-1.5 text-ink focus:border-ink focus:outline-none"
        />
      </div>

      <div className="mt-6 flex flex-wrap items-center justify-between gap-4 border-y border-line py-4">
        <p className="text-[16px]">
          <b>{filtered.length}</b> {describe}{filtered.length === 1 ? "review" : "reviews"}
          {topTopic && filtered.length > 1 ? <span className="text-ink-soft">, mostly about <b className="capitalize text-ink">{topTopic[0]}</b> ({topTopic[1]})</span> : null}
        </p>
        <div className="flex flex-wrap items-center gap-2">
          <label className="flex items-center gap-2 text-[14px] text-ink-soft">
            Translate to
            <select value={lang} onChange={(e) => { setLang(e.target.value); savePref("gulfmix.lang", e.target.value); }} className="rounded-full border border-line bg-card px-3 py-1.5 text-ink">
              {LANGUAGES.map((l) => <option key={l}>{l}</option>)}
            </select>
          </label>
          <Button variant="quiet" className="!px-3.5 !py-1.5 text-[14px]" onClick={translateVisible} disabled={(!aiEnabled && lang !== "English") || busy || !filtered.length}>
            {busy === "translate" ? "Translating…" : "Translate"}
          </Button>
          <Button className="!px-3.5 !py-1.5 text-[14px]" onClick={summarise} disabled={!aiEnabled || busy || !filtered.length}>
            {busy === "summary" ? "Summarising…" : "Summarise these"}
          </Button>
        </div>
      </div>
      {!aiEnabled && <p className="mt-2 text-[13px] text-ink-soft">Without the AI key, Translate gives a rough word-by-word meaning in English, and Summarise is off.</p>}
      <ErrorNote>{error}</ErrorNote>

      {summary && (
        <div className="mt-5 rounded-2xl border border-sea/40 bg-sea/5 p-5 text-[15.5px] leading-relaxed">
          <p className="mb-2 font-medium">Summary of these {filtered.length} {describe}reviews</p>
          {summary.split("\n").filter((l) => l.trim()).map((l, i) => <p key={i}>{l.replace(/\*\*/g, "")}</p>)}
        </div>
      )}

      <ul className="mt-2 divide-y divide-line">
        {visible.map((r, i) => {
          const t = translations[key(r.text)];
          return (
            <li key={r.id || i} className={`grid gap-1 py-4 sm:gap-6 ${inbox ? "md:grid-cols-[minmax(0,1fr)_minmax(0,0.8fr)]" : "sm:grid-cols-[minmax(0,1fr)_auto]"}`}>
              <div className="min-w-0">
                <p dir="auto" className="text-[16.5px] leading-relaxed">{r.text}</p>
                {t?.rough ? <p className="mt-1 text-[15px] text-ink-soft"><span className="text-ink">Rough meaning:</span> {t.rough}</p>
                  : t && t !== r.text ? <p dir="auto" className="mt-1 text-[15px] text-ink-soft"><span className="text-ink">{lang}:</span> {t}</p>
                  : !t && <ShowInEnglish text={r.text} style={r.style} />}
                <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[13px] text-ink-soft">
                  <span className="flex items-center gap-1.5"><i aria-hidden className={`h-2 w-2 rounded-full ${SENTIMENT_STYLE[r.sentiment].bg}`} />{SENTIMENT_STYLE[r.sentiment].label}</span>
                  <span className="capitalize">{r.topic}</span>
                  <span>{STYLE_LABEL[r.style] || r.style}</span>
                  {inbox && r.date && <span>{fmtDay(r.date)}</span>}
                  {inbox && r.branch && <span>{r.branch}</span>}
                  {inbox && r.source && <span>{r.source}</span>}
                  {inbox && r.replied === true && <span className="text-sea">Replied</span>}
                  {inbox && r.replied === false && <span className={r.sentiment === "positive" ? "" : "text-crimson"}>Not replied</span>}
                  {onCheck && <CheckSentiment review={r} onCheck={onCheck} />}
                </div>
              </div>
              {inbox && (
                <div className="flex flex-col items-start gap-2 md:items-end">
                  {r.replied !== true && r.sentiment !== "positive" && <div className="w-full md:max-w-sm"><ReplyBox review={r} business={business} compact /></div>}
                  {onMarkReplied && r.id && r.replied !== true && (
                    <button onClick={() => onMarkReplied(r.id, true)} className="text-[13px] text-ink-soft underline underline-offset-4 hover:text-ink">Mark as replied</button>
                  )}
                  {onMarkReplied && r.id && r.replied === true && (
                    <button onClick={() => onMarkReplied(r.id, false)} className="text-[13px] text-ink-soft underline underline-offset-4 hover:text-ink">Mark as not replied</button>
                  )}
                </div>
              )}
            </li>
          );
        })}
      </ul>
      {!filtered.length && <p className="py-6 text-[15px] text-ink-soft">No reviews match these filters. Try "All" or clear the search.</p>}
      {filtered.length > shown && (
        <Button variant="quiet" className="mt-4" onClick={() => setShown(shown + PAGE)}>Show {Math.min(PAGE, filtered.length - shown)} more</Button>
      )}
    </section>
  );
}
