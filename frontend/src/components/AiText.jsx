/** Shows text written by the AI cleanly: **bold** becomes bold, "# Heading" a heading, "- item" a bullet list and
 *  "1. item" a numbered list, instead of showing the raw stars and symbols. */

function inline(text, key) {
  // **bold** (and __bold__) -> <strong>; stray single * or _ used for emphasis are dropped
  const parts = String(text).split(/(\*\*[^*]+\*\*|__[^_]+__)/g);
  return parts.map((p, i) => {
    if (/^\*\*[^*]+\*\*$/.test(p) || /^__[^_]+__$/.test(p)) return <strong key={`${key}-${i}`} className="font-semibold text-ink">{p.slice(2, -2)}</strong>;
    return p.replace(/(^|[\s(\[])\*(\S[^*]*\S|\S)\*(?=$|[\s.,!?:;)\]])/g, "$1$2");
  });
}

export default function AiText({ text, className = "" }) {
  if (!text) return null;
  const lines = String(text).replace(/\r/g, "").split("\n");
  const blocks = [];
  for (const raw of lines) {
    const line = raw.trimEnd();
    const bullet = line.match(/^\s*[-*•]\s+(.*)$/);
    const number = line.match(/^\s*(\d+)[.)]\s+(.*)$/);
    const heading = line.match(/^\s*#{1,6}\s+(.*)$/);
    const last = blocks[blocks.length - 1];
    if (bullet) {
      if (last?.type === "ul") last.items.push(bullet[1]); else blocks.push({ type: "ul", items: [bullet[1]] });
    } else if (number) {
      if (last?.type === "ol") last.items.push(number[2]); else blocks.push({ type: "ol", items: [number[2]] });
    } else if (heading) {
      blocks.push({ type: "h", text: heading[1].replace(/\*\*/g, "") });
    } else if (line.trim()) {
      blocks.push({ type: "p", text: line.trim() });
    }
  }
  return (
    <div className={`space-y-2 ${className}`}>
      {blocks.map((b, i) => {
        if (b.type === "h") return <p key={i} className="pt-1 font-semibold text-ink">{b.text}</p>;
        if (b.type === "ul") return <ul key={i} className="list-disc space-y-1 pl-5">{b.items.map((t, j) => <li key={j}>{inline(t, `${i}-${j}`)}</li>)}</ul>;
        if (b.type === "ol") return <ol key={i} className="list-decimal space-y-1 pl-5">{b.items.map((t, j) => <li key={j}>{inline(t, `${i}-${j}`)}</li>)}</ol>;
        return <p key={i}>{inline(b.text, i)}</p>;
      })}
    </div>
  );
}
