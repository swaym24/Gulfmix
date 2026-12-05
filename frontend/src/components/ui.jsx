import { useState } from "react";
import { SENTIMENT_STYLE } from "../lib/samples";

export function Button({ variant = "primary", className = "", ...props }) {
  const styles = {
    primary: "bg-ink text-paper hover:bg-sea disabled:bg-stone",
    quiet: "bg-transparent text-ink border border-line hover:border-ink disabled:text-stone",
  };
  return (
    <button
      className={`inline-flex items-center gap-2 rounded-full px-5 py-2.5 text-[15px] font-medium transition-colors disabled:cursor-not-allowed ${styles[variant]} ${className}`}
      {...props}
    />
  );
}

export function ErrorNote({ children }) {
  if (!children) return null;
  return (
    <p role="alert" className="mt-4 rounded-lg border border-crimson/30 bg-crimson/5 px-4 py-3 text-[15px] text-crimson">
      {children}
    </p>
  );
}

/** The review text with each word marked by writing script. */
export function MarkedText({ tokens, large = false }) {
  return (
    <p dir="auto" className={`ink-in leading-[1.55] ${large ? "text-[26px] sm:text-[30px] font-light" : "text-[17px]"}`}>
      {tokens.map((t, i) => (
        <span
          key={i}
          style={{ animationDelay: `${i * 35}ms` }}
          className={t.script === "arabizi" ? "mark-arabizi" : t.script === "arabic" ? "mark-arabic" : ""}
        >
          {t.word}{" "}
        </span>
      ))}
    </p>
  );
}

export function ScriptLegend() {
  return (
    <div className="flex flex-wrap gap-x-5 gap-y-1 text-[13px] text-ink-soft">
      <span><span className="mark-arabizi px-1">abc</span> Arabizi</span>
      <span><span className="mark-arabic">عربي</span> Arabic script</span>
      <span>abc English</span>
    </div>
  );
}

/** Three-part bar showing negative / neutral / positive scores or counts. */
export function SentimentBar({ values, height = "h-2.5" }) {
  const keys = ["negative", "neutral", "positive"];
  const total = keys.reduce((a, k) => a + (Number(values[k]) || 0), 0) || 1;
  return (
    <div className={`flex w-full overflow-hidden rounded-full bg-line/60 ${height}`}>
      {["negative", "neutral", "positive"].map((k) =>
        values[k] ? (
          <div
            key={k}
            className={SENTIMENT_STYLE[k].bg}
            style={{ width: `${(values[k] / total) * 100}%` }}
            title={`${SENTIMENT_STYLE[k].label}: ${values[k]}`}
          />
        ) : null
      )}
    </div>
  );
}

export function CopyButton({ text }) {
  const [done, setDone] = useState(false);
  return (
    <Button
      variant="quiet"
      className="!px-3 !py-1.5 text-[13px]"
      onClick={async () => {
        try { await navigator.clipboard.writeText(text); setDone(true); setTimeout(() => setDone(false), 1500); } catch { /* ignore */ }
      }}
    >
      {done ? "Copied" : "Copy"}
    </Button>
  );
}
