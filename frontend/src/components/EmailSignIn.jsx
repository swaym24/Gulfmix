import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import { Button } from "./ui";

/** Sign in with a 6-digit code sent to your email. */
export default function EmailSignIn({ onSignedIn }) {
  const [email, setEmail] = useState("");
  const [step, setStep] = useState("email");      // email, code
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [wait, setWait] = useState(0);
  const codeRef = useRef(null);

  useEffect(() => {
    if (!wait) return;
    const t = setTimeout(() => setWait(wait - 1), 1000);
    return () => clearTimeout(t);
  }, [wait]);

  async function send(e) {
    e?.preventDefault();
    setBusy(true); setError(""); setNote("");
    try {
      const r = await api.emailStart(email.trim());
      setStep("code"); setWait(60); setCode("");
      setNote(r.sent ? `We sent a 6-digit code to ${r.email}. It works for 10 minutes.`
        : "This server can't send emails yet (add BREVO_API_KEY and EMAIL_FROM to backend/.env), so the code is in the backend terminal for now.");
      setTimeout(() => codeRef.current?.focus(), 50);
    } catch (err) { setError(err.message); } finally { setBusy(false); }
  }

  async function verify(e) {
    e?.preventDefault();
    if (code.length !== 6) { setError("Type all 6 digits."); return; }
    setBusy(true); setError("");
    try { onSignedIn(await api.emailVerify(email.trim(), code)); }
    catch (err) { setError(err.message); setCode(""); codeRef.current?.focus(); } finally { setBusy(false); }
  }

  const field = "rounded-full border border-line bg-card px-4 py-2 text-[16px] focus:border-ink focus:outline-none";
  return (
    <div>
      {step === "email" ? (
        <form onSubmit={send} className="flex flex-wrap gap-2">
          <label htmlFor="signin-email" className="sr-only">Email</label>
          <input id="signin-email" type="email" autoComplete="email" value={email} onChange={(e) => { setEmail(e.target.value); setError(""); }}
            placeholder="you@gmail.com or you@company.ae" className={`min-w-0 flex-1 ${field}`} required />
          <Button type="submit" disabled={busy || !email.trim()}>{busy ? "Sending…" : "Email me a code"}</Button>
        </form>
      ) : (
        <form onSubmit={verify}>
          {note && <p className="mb-3 text-[15px] text-ink-soft">{note}</p>}
          <div className="flex flex-wrap items-center gap-2">
            <label htmlFor="signin-code" className="sr-only">6-digit code</label>
            <input id="signin-code" ref={codeRef} inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code}
              onChange={(e) => { setCode(e.target.value.replace(/\D/g, "").slice(0, 6)); setError(""); }}
              placeholder="••••••" className={`w-40 text-center font-mono tracking-[0.3em] ${field}`} />
            <Button type="submit" disabled={busy || code.length !== 6}>{busy ? "Checking…" : "Sign in"}</Button>
          </div>
          <div className="mt-3 flex flex-wrap gap-4 text-[14px] text-ink-soft">
            <button type="button" onClick={() => send()} disabled={wait > 0 || busy} className="underline underline-offset-4 disabled:no-underline disabled:opacity-60">
              {wait > 0 ? `Send a new code in ${wait}s` : "Send a new code"}
            </button>
            <button type="button" onClick={() => { setStep("email"); setError(""); setNote(""); }} className="underline underline-offset-4">Use another email</button>
          </div>
        </form>
      )}
      {error && <p role="alert" className="mt-3 text-[14px] text-crimson">{error}</p>}
    </div>
  );
}
