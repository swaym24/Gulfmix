import { useState } from "react";
import { api, ensureWorkspace } from "../lib/api";
import { Button } from "./ui";

const yesterday = () => new Date(Date.now() - 86400000).toISOString().slice(0, 10);
const dayBefore = (d) => new Date(new Date(d + "T00:00:00Z").getTime() - 86400000).toISOString().slice(0, 10);

/** For small shops: type one day's takings. Saving the same day again replaces it. */
export default function ManualSales({ company, onSaved, compact = false }) {
  const branches = company?.branches?.map((b) => b.name) || [];
  const [day, setDay] = useState(yesterday());
  const [branch, setBranch] = useState(branches[0] || "");
  const [amount, setAmount] = useState("");
  const [orders, setOrders] = useState("");
  const [channel, setChannel] = useState("");
  const [currency, setCurrency] = useState(company?.currency || "AED");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState({ ok: "", error: "" });

  async function save(e) {
    e.preventDefault();
    const value = Number(String(amount).replace(/,/g, ""));
    if (!amount || Number.isNaN(value) || value < 0) { setMsg({ ok: "", error: "Type the day's sales as a number, e.g. 4200." }); return; }
    setBusy(true); setMsg({ ok: "", error: "" });
    try {
      await ensureWorkspace(company?.name || "");
      await api.salesManual({ day, amount: value, branch, channel, currency, orders: orders === "" ? null : Number(orders) });
      setMsg({ ok: `Saved ${new Date(day + "T00:00:00").toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" })}. Next: the day before.`, error: "" });
      setDay(dayBefore(day)); setAmount(""); setOrders("");
      onSaved?.();
    } catch (err) { setMsg({ ok: "", error: err.message }); } finally { setBusy(false); }
  }

  const field = "rounded-xl border border-line bg-paper px-3 py-2 text-[15px] focus:border-ink focus:outline-none";
  return (
    <form onSubmit={save} className={compact ? "" : "rounded-2xl border border-line bg-card p-6"}>
      {!compact && (
        <>
          <h2 className="text-[22px] font-semibold">Type in your sales</h2>
          <p className="mt-1 text-[15px] text-ink-soft">No till system? Enter each day's total from your cash register or card machine. It takes seconds a day.</p>
        </>
      )}
      <div className="mt-4 flex flex-wrap items-end gap-3">
        <label className="flex flex-col gap-1 text-[13px] text-ink-soft">Date
          <input type="date" value={day} max={new Date().toISOString().slice(0, 10)} onChange={(e) => setDay(e.target.value)} className={field} required />
        </label>
        {branches.length > 1 && (
          <label className="flex flex-col gap-1 text-[13px] text-ink-soft">Branch
            <select value={branch} onChange={(e) => setBranch(e.target.value)} className={field}>
              {branches.map((b) => <option key={b}>{b}</option>)}
            </select>
          </label>
        )}
        <label className="flex flex-col gap-1 text-[13px] text-ink-soft">Sales
          <span className="flex gap-1">
            <select value={currency} onChange={(e) => setCurrency(e.target.value)} aria-label="Currency" className={field}>
              {["AED", "USD", "INR"].map((c) => <option key={c}>{c}</option>)}
            </select>
            <input inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} placeholder="4,200" aria-label="Sales amount" className={`w-32 ${field}`} />
          </span>
        </label>
        <label className="flex flex-col gap-1 text-[13px] text-ink-soft">Orders (optional)
          <input inputMode="numeric" value={orders} onChange={(e) => setOrders(e.target.value.replace(/\D/g, ""))} placeholder="52" className={`w-24 ${field}`} />
        </label>
        <label className="flex flex-col gap-1 text-[13px] text-ink-soft">Type (optional)
          <select value={channel} onChange={(e) => setChannel(e.target.value)} className={field}>
            <option value="">All sales</option><option value="dine-in">Dine-in / in store</option>
            <option value="delivery">Delivery</option><option value="takeaway">Takeaway</option>
          </select>
        </label>
        <Button type="submit" disabled={busy}>{busy ? "Saving…" : "Save day"}</Button>
      </div>
      {msg.ok && <p className="mt-3 text-[14px] text-sea">{msg.ok}</p>}
      {msg.error && <p role="alert" className="mt-3 text-[14px] text-crimson">{msg.error}</p>}
    </form>
  );
}
