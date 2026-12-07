import { useState } from "react";
import { api } from "../lib/api";
import { Button } from "./ui";

/** What GulfMix emails the company's people by itself, and a button to see the Monday email now. */
export default function EmailSettings({ company, isOwner, onChange }) {
  const [busy, setBusy] = useState("");
  const [msg, setMsg] = useState({ ok: "", error: "" });

  async function toggle(field, value) {
    setBusy(field); setMsg({ ok: "", error: "" });
    try { onChange?.(await api.patchCompany({ [field]: value })); } catch (e) { setMsg({ ok: "", error: e.message }); } finally { setBusy(""); }
  }
  async function test() {
    setBusy("test"); setMsg({ ok: "", error: "" });
    try {
      const r = await api.testEmail();
      setMsg({ ok: r.email_ready ? `Sent last week's report to ${r.to}.` : "Email isn't set up on this server yet, so the email was printed in the backend terminal instead.", error: "" });
    } catch (e) { setMsg({ ok: "", error: e.message }); } finally { setBusy(""); }
  }
  const options = [
    ["notify_weekly", "Weekly report every Monday", "Last week's sales against the week before and last year, each branch, and this week's estimate."],
    ["notify_alerts", "Alert on an unusual day", "When a day's sales were far from what GulfMix expected, so you can check for a closed branch, a big order or a till problem."],
  ];
  return (
    <section aria-labelledby="emails-title" className="mt-10">
      <h2 id="emails-title" className="text-[26px] font-semibold">Emails</h2>
      <p className="mt-1 text-[15px] text-ink-soft">Sent to everyone in the company{isOwner ? "" : ". Only the owner can change these"}.</p>
      <div className="mt-3 space-y-2">
        {options.map(([field, label, hint]) => (
          <label key={field} className="flex cursor-pointer items-start gap-3 rounded-xl border border-line bg-card px-4 py-3">
            <input type="checkbox" checked={!!company?.[field]} disabled={!isOwner || busy === field}
              onChange={(e) => toggle(field, e.target.checked)} className="mt-1 h-4 w-4 accent-[var(--color-sea)]" />
            <span><span className="block text-[15px] font-medium">{label}</span><span className="block text-[13px] text-ink-soft">{hint}</span></span>
          </label>
        ))}
      </div>
      <Button variant="quiet" className="mt-4 !px-4 !py-1.5 text-[14px]" onClick={test} disabled={busy === "test"}>
        {busy === "test" ? "Sending…" : "Email me last week's report now"}
      </Button>
      {msg.ok && <p className="mt-3 text-[15px] text-sea">{msg.ok}</p>}
      {msg.error && <p role="alert" className="mt-3 text-[15px] text-crimson">{msg.error}</p>}
    </section>
  );
}
