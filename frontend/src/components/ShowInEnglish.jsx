import { useEffect, useState } from "react";
import { api } from "../lib/api";

// Each review is translated once per visit. Reviews that appear together are sent in one request.
const done = new Map();          // text -> { text, rough } | { error }
const waiting = new Map();       // text -> [callbacks]
let timer = null;

function flush() {
  timer = null;
  const texts = [...waiting.keys()].slice(0, 50);
  const calls = texts.map((t) => [t, waiting.get(t)]);
  texts.forEach((t) => waiting.delete(t));
  if (waiting.size) timer = setTimeout(flush, 0);
  api.translate(texts)
    .then((r) => calls.forEach(([t, cbs], i) => {
      const v = { text: r.translations[i], rough: !!r.rough };
      done.set(t, v); cbs.forEach((cb) => cb(v));
    }))
    .catch(() => calls.forEach(([, cbs]) => cbs.forEach((cb) => cb({ error: true }))));
}

function translate(text, cb) {
  if (done.has(text)) return cb(done.get(text));
  waiting.set(text, [...(waiting.get(text) || []), cb]);
  if (!timer) timer = setTimeout(flush, 30);
}

const same = (a, b) => a.trim().toLowerCase() === (b || "").trim().toLowerCase();

/** The English meaning in small, light text under an Arabizi or Arabic review. Uses the AI when it's on,
 *  otherwise a rough word-by-word meaning from GulfMix's Gulf Arabic word list. */
export default function ShowInEnglish({ text, style }) {
  const [shown, setShown] = useState(() => done.get(text) || null);
  const skip = !text || style === "english";
  useEffect(() => {
    if (skip || shown) return;
    let alive = true;
    translate(text, (v) => { if (alive) setShown(v); });
    return () => { alive = false; };
  }, [text, skip]);   // eslint-disable-line react-hooks/exhaustive-deps

  if (skip || !shown || shown.error || !shown.text || same(shown.text, text)) return null;
  return (
    <p className="mt-1 text-[13.5px] leading-relaxed text-ink-soft"
      title={shown.rough ? "Rough word-by-word meaning from GulfMix's Gulf Arabic word list. Turn on the AI for a full translation." : "Translated by the AI"}>
      {shown.rough ? "Roughly: " : "In English: "}{shown.text}
    </p>
  );
}
