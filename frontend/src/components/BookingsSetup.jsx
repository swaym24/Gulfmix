import { useRef, useState } from "react";
import { api, ensureWorkspace } from "../lib/api";
import { Button } from "./ui";

const yesterday = () => new Date(Date.now() - 86400000).toISOString().slice(0, 10);

function downloadTemplate() {
  const csv = "﻿date,time,status,service,staff,branch,client,price,booked on\n2026-12-01,10:30,completed,Haircut,Maya,JLT,0501234567,120,2026-11-25\n2026-12-01,12:00,no-show,Blow-dry,Noor,JLT,client@email.com,90,2026-11-10\n2026-12-02,16:00,cancelled,Facial,Sara,JLT,0559876543,320,2026-11-30\n";
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
  Object.assign(document.createElement("a"), { href: url, download: "gulfmix-appointments-template.csv" }).click();
  URL.revokeObjectURL(url);
}

/** The three ways appointments get into GulfMix: an export from the booking app, counting by hand, or sample data. */
export default function BookingsSetup({ branches = [], onSaved, showSample = false }) {
  const fileRef = useRef(null);
  const [busy, setBusy] = useState("");
  const [msg, setMsg] = useState({ ok: "", error: "" });
  const [day, setDay] = useState(yesterday());
  const [branch, setBranch] = useState(branches[0] || "");
  const [counts, setCounts] = useState({ completed: "", no_show: "", cancelled: "" });

  async function run(label, fn) {
    setBusy(label); setMsg({ ok: "", error: "" });
    try { await ensureWorkspace(); const ok = await fn(); setMsg({ ok, error: "" }); onSaved?.(); }
    catch (e) { setMsg({ ok: "", error: e.message }); } finally { setBusy(""); }
  }
  const upload = (file) => file && run("upload", async () => {
    const r = await api.bookingsUpload(file);
    return `Saved ${r.added} appointments${r.updated ? ` and updated ${r.updated}` : ""} (${r.first_day} to ${r.last_day})${r.skipped ? `. Skipped ${r.skipped} rows without a date or status` : ""}.`;
  });
  const saveDay = (e) => {
    e.preventDefault();
    run("day", async () => {
      const n = (v) => Math.max(0, parseInt(v || "0", 10) || 0);
      await api.bookingsDay({ day, branch, completed: n(counts.completed), no_show: n(counts.no_show), cancelled: n(counts.cancelled) });
      setCounts({ completed: "", no_show: "", cancelled: "" });
      return `Saved ${new Date(day + "T00:00:00").toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" })}.`;
    });
  };
  const field = "w-20 rounded-lg border border-line bg-paper px-2 py-1.5 text-[15px] focus:border-ink focus:outline-none";

  return (
    <div>
      <p className="text-[15px] text-ink-soft">
        GulfMix can't see your diary by itself: the numbers come from wherever bookings are kept. Pick whichever fits.
      </p>
      <div className="mt-4 grid gap-3 lg:grid-cols-2">
        <div className="rounded-xl border border-line p-4">
          <h3 className="text-[16px] font-medium">Upload an export from your booking app</h3>
          <p className="mt-1 text-[13px] text-ink-soft">
            Most booking apps can export an appointments list as CSV. It needs a date and a status (completed, no-show, cancelled).
            Time, client, service, staff, price and the date it was booked make the no-show predictions much better. Client phone numbers and emails are scrambled before saving.
          </p>
          <input ref={fileRef} type="file" accept=".csv,text/csv" className="sr-only" onChange={(e) => { upload(e.target.files[0]); e.target.value = ""; }} />
          <div className="mt-3 flex flex-wrap gap-2">
            <Button className="!px-4 !py-1.5 text-[14px]" onClick={() => fileRef.current?.click()} disabled={!!busy}>{busy === "upload" ? "Reading…" : "Choose CSV file"}</Button>
            <Button variant="quiet" className="!px-4 !py-1.5 text-[14px]" onClick={downloadTemplate}>Download template</Button>
          </div>
        </div>
        <form onSubmit={saveDay} className="rounded-xl border border-line p-4">
          <h3 className="text-[16px] font-medium">Count them by hand</h3>
          <p className="mt-1 text-[13px] text-ink-soft">At the end of each day, staff type how many came, didn't come and cancelled. Saving a day again replaces it.</p>
          <div className="mt-3 flex flex-wrap items-end gap-3 text-[14px]">
            <label className="flex flex-col gap-1">Day<input type="date" value={day} max={new Date().toISOString().slice(0, 10)} onChange={(e) => setDay(e.target.value)} className="rounded-lg border border-line bg-paper px-2 py-1.5" /></label>
            {branches.length > 1 && (
              <label className="flex flex-col gap-1">Branch
                <select value={branch} onChange={(e) => setBranch(e.target.value)} className="rounded-lg border border-line bg-paper px-2 py-1.5">{branches.map((b) => <option key={b}>{b}</option>)}</select>
              </label>
            )}
            {[["completed", "Came"], ["no_show", "No-show"], ["cancelled", "Cancelled"]].map(([k, label]) => (
              <label key={k} className="flex flex-col gap-1">{label}
                <input inputMode="numeric" value={counts[k]} onChange={(e) => setCounts({ ...counts, [k]: e.target.value.replace(/\D/g, "") })} className={field} placeholder="0" />
              </label>
            ))}
            <Button type="submit" variant="quiet" className="!px-4 !py-1.5 text-[14px]" disabled={!!busy}>{busy === "day" ? "Saving…" : "Save day"}</Button>
          </div>
        </form>
      </div>
      <p className="mt-3 text-[13px] text-ink-soft">
        Counting by hand gives totals, show rates and a bookings forecast. The per-booking no-show predictions need the export, because they learn from each client's history.
      </p>
      {showSample && (
        <p className="mt-3 text-[15px] text-ink-soft">
          Just looking?{" "}
          <button onClick={() => run("sample", async () => { await api.bookingsSample(); return "Sample salon loaded."; })} disabled={!!busy}
            className="underline underline-offset-4 hover:text-ink">{busy === "sample" ? "Creating sample appointments…" : "Try it with a sample two-branch salon"}</button>
        </p>
      )}
      {msg.ok && <p className="mt-3 text-[15px] text-sea">{msg.ok}</p>}
      {msg.error && <p role="alert" className="mt-3 text-[15px] text-crimson">{msg.error}</p>}
    </div>
  );
}
