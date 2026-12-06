import { useMemo, useRef, useState } from "react";

const W = 1000, H = 330, L = 96, R = 52, T = 18, B = 40;

/**
 * Weekly sales (line, left axis) with the share of negative reviews (bars, right axis),
 * and the forecast continuing as a dashed line. Hover to see one week's numbers.
 */
export default function SalesChart({ series, forecast = [], money, compact }) {
  const [hover, setHover] = useState(null);
  const [show, setShow] = useState("both");        // sales | complaints | both
  const sales = show !== "complaints", complaints = show !== "sales";
  const box = useRef(null);

  const all = useMemo(() => [
    ...series.map((s) => ({ ...s, kind: "actual" })),
    ...(show === "complaints" ? [] : forecast.map((f) => ({ week: f.week, amount: f.amount, kind: "forecast" }))),
  ], [series, forecast, show]);

  const n = all.length;
  const maxY = Math.max(...all.map((d) => d.amount), 1) * 1.1;
  const maxP = Math.max(40, ...series.map((d) => d.negative_share || 0)) * 1.15;
  const x = (i) => L + (n === 1 ? (W - L - R) / 2 : (i / (n - 1)) * (W - L - R));
  const y = (v) => T + (1 - v / maxY) * (H - T - B);
  const yp = (v) => T + (1 - v / maxP) * (H - T - B);
  const bw = Math.max(2, ((W - L - R) / n) * 0.6);

  const actual = all.map((d, i) => [d, i]).filter(([d]) => d.kind === "actual" && !d.partial);
  const line = actual.map(([d, i], k) => `${k ? "L" : "M"}${x(i).toFixed(1)},${y(d.amount).toFixed(1)}`).join(" ");
  const lastActual = actual[actual.length - 1];
  const fc = all.map((d, i) => [d, i]).filter(([d]) => d.kind === "forecast");
  const fcLine = lastActual && fc.length
    ? [`M${x(lastActual[1])},${y(lastActual[0].amount)}`, ...fc.map(([d, i]) => `L${x(i).toFixed(1)},${y(d.amount).toFixed(1)}`)].join(" ")
    : "";

  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => f * maxY);
  const pticks = [0, 0.5, 1].map((f) => Math.round((f * maxP) / 5) * 5);
  const months = all.map((d, i) => [new Date(d.week + "T00:00:00"), i])
    .filter(([dt, i], k, arr) => k === 0 || dt.getMonth() !== arr[k - 1][0].getMonth())
    .filter((_, k, arr) => arr.length <= 14 || k % 2 === 0);

  function move(e) {
    const r = box.current.getBoundingClientRect();
    const px = ((e.clientX - r.left) / r.width) * W;
    const i = Math.round(((px - L) / (W - L - R)) * (n - 1));
    setHover(i >= 0 && i < n ? i : null);
  }
  const h = hover !== null ? all[hover] : null;

  return (
    <div className="relative">
      <svg ref={box} viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img"
        aria-label="Weekly sales as a line and the share of negative reviews as bars"
        onMouseMove={move} onMouseLeave={() => setHover(null)}>
        {sales && ticks.map((v) => (
          <g key={v}>
            <line x1={L} x2={W - R} y1={y(v)} y2={y(v)} stroke="var(--color-line)" strokeWidth="1" />
            <text x={L - 10} y={y(v) + 4} textAnchor="end" className="fill-ink-soft text-[12px]">{compact(v)}</text>
          </g>
        ))}
        {complaints && pticks.map((v) => (
          <text key={v} x={W - R + 10} y={yp(v) + 4} className="fill-ink-soft text-[12px]">{v}%</text>
        ))}
        {complaints && all.map((d, i) => d.negative_share != null && (
          <rect key={d.week} x={x(i) - bw / 2} y={yp(d.negative_share)} width={bw} height={H - B - yp(d.negative_share)}
            rx="1.5" fill="var(--color-crimson)" opacity={hover === i ? 0.75 : d.partial ? 0.2 : 0.42} />
        ))}
        {sales && <path d={line} fill="none" stroke="var(--color-sea)" strokeWidth="2.5" strokeLinejoin="round" />}
        {sales && all.filter((d) => d.kind === "actual").length < 4 && all.map((d, i) => d.kind === "actual" && (
          <circle key={`p${d.week}`} cx={x(i)} cy={y(d.amount)} r="5" fill="var(--color-sea)" opacity={d.partial ? 0.5 : 1} />
        ))}
        {sales && fcLine && <path d={fcLine} fill="none" stroke="var(--color-ink-soft)" strokeWidth="2" strokeDasharray="6 6" />}
        {months.map(([dt, i]) => (
          <text key={i} x={x(i)} y={H - 14} textAnchor="middle" className="fill-ink-soft text-[12px]">
            {dt.toLocaleDateString(undefined, { month: "short", year: dt.getMonth() === 0 || i === 0 ? "2-digit" : undefined })}
          </text>
        ))}
        {h && (
          <g>
            <line x1={x(hover)} x2={x(hover)} y1={T} y2={H - B} stroke="var(--color-ink-soft)" strokeWidth="1" opacity="0.5" />
            {sales && <circle cx={x(hover)} cy={y(h.amount)} r="4.5" fill={h.kind === "forecast" ? "var(--color-ink-soft)" : "var(--color-sea)"} />}
          </g>
        )}
      </svg>

      {h && (
        <div className="pointer-events-none absolute top-2 rounded-xl border border-line bg-card px-3 py-2 text-[13px] shadow-sm"
          style={{ left: `${Math.min(78, Math.max(2, (x(hover) / W) * 100 - 8))}%` }}>
          <p className="text-ink-soft">Week of {new Date(h.week + "T00:00:00").toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })}</p>
          {sales && <p className="font-medium">{h.kind === "forecast" ? "Forecast " : ""}{money(h.amount)}</p>}
          {h.kind === "actual" && complaints && (
            <p className="text-ink-soft">
              {h.reviews ? `${h.negative_share}% negative of ${h.reviews} review${h.reviews > 1 ? "s" : ""}` : "No dated reviews"}
              {h.partial ? " (part week)" : ""}
            </p>
          )}
        </div>
      )}

      <div className="mt-2 flex flex-wrap items-center gap-x-6 gap-y-2 text-[13px] text-ink-soft">
        <div role="group" aria-label="Show on the chart" className="flex rounded-full border border-line p-0.5">
          {[["sales", "Sales"], ["complaints", "Complaints"], ["both", "Both"]].map(([id, label]) => (
            <button key={id} type="button" aria-pressed={show === id} onClick={() => setShow(id)}
              className={`rounded-full px-3 py-0.5 text-[13px] ${show === id ? "bg-ink text-paper" : "text-ink-soft hover:text-ink"}`}>{label}</button>
          ))}
        </div>
        {sales && <span className="flex items-center gap-2"><i className="h-[3px] w-5 rounded bg-sea" />Weekly sales</span>}
        {complaints && <span className="flex items-center gap-2"><i className="h-3 w-3 rounded-sm bg-crimson/40" />Negative reviews (% of that week's reviews)</span>}
        {sales && fcLine && <span className="flex items-center gap-2"><i className="w-5 border-t-2 border-dashed border-ink-soft" />Forecast</span>}
      </div>
    </div>
  );
}
