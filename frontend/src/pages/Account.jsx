import { useEffect, useState } from "react";
import { api, getWorkspaceKey } from "../lib/api";
import { typeLabel } from "../lib/company";
import { Button, CopyButton, ErrorNote } from "../components/ui";
import EmailSettings from "../components/EmailSettings";
import GoogleSignIn from "../components/GoogleSignIn";
import EmailSignIn from "../components/EmailSignIn";

/** Sign in, your team, company settings and the private code. */
export default function Account({ user, role, companies, company, theme, signInReady, onSignIn, onSignedIn, onSignOut, onStartOver, onDemo, demoBusy, onSwitch, go,
                                  onEditCompany, onNewCompany, onKeyChange, onCompanyChange }) {
  const [people, setPeople] = useState(null);
  const [email, setEmail] = useState("");
  const [error, setError] = useState("");
  const [showCode, setShowCode] = useState(false);
  const isOwner = role === "owner";

  useEffect(() => {
    if (user && role) api.people().then(setPeople).catch((e) => setError(e.message));
  }, [user, role]);

  async function invite(e) {
    e.preventDefault(); setError("");
    try { setPeople({ ...people, ...(await api.invite(email.trim())) }); setEmail(""); } catch (err) { setError(err.message); }
  }
  async function uninvite(id) {
    try { setPeople({ ...people, ...(await api.uninvite(id)) }); } catch (err) { setError(err.message); }
  }
  async function remove(m) {
    if (!window.confirm(`Remove ${m.email} from ${company?.name || "this company"}? They lose access straight away.`)) return;
    try {
      const r = await api.removeMember(m.id);
      onKeyChange(r.workspace_key);
      setPeople({ ...people, ...r });
    } catch (err) { setError(err.message); }
  }

  const key = getWorkspaceKey();

  if (!user) {
    return (
      <div className="max-w-3xl">
        <h1 className="text-[40px] font-semibold leading-[1.02] sm:text-[48px]">Sign in</h1>
        <p className="mt-3 max-w-[60ch] text-[17px] text-ink-soft">
          Sign in to keep your company's reviews and sales on every device and to invite your team.
          {key ? " Anything you've already set up in this browser comes with you." : ""}
        </p>
        <div className="mt-8 max-w-md">
          <h2 className="text-[18px] font-semibold">With your email</h2>
          <div className="mt-3"><EmailSignIn onSignedIn={onSignedIn} /></div>
          {signInReady && (
            <>
              <p className="my-6 text-[14px] text-ink-soft">or</p>
              <GoogleSignIn onCredential={onSignIn} theme={theme} />
            </>
          )}
        </div>
      {onDemo && (
        <div className="mt-8 border-t border-line pt-6">
          <h2 className="text-[18px] font-semibold">Just looking?</h2>
          <p className="mt-1 text-[15px] text-ink-soft">Open a demo café and salon with sample sales, reviews and bookings, and a guided tour of every page. No account needed.</p>
          <Button variant="quiet" className="mt-3" onClick={onDemo} disabled={demoBusy}>{demoBusy || "Try the demo"}</Button>
        </div>
      )}
        <ErrorNote>{error}</ErrorNote>
        {key && (
          <section className="mt-12 border-t border-line pt-6 text-[14px] text-ink-soft">
            <p>Using GulfMix without an account? This private code opens your data on another device:</p>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <code className="rounded-lg bg-tide px-2.5 py-1 text-[13px] text-ink">{showCode ? key : "••••••••••••"}</code>
              <Button variant="quiet" className="!px-3 !py-1 text-[13px]" onClick={() => setShowCode(!showCode)}>{showCode ? "Hide" : "Show"}</Button>
              <CopyButton text={key} />
            </div>
          </section>
        )}
        <section aria-labelledby="restart-title" className="mt-10 border-t border-line pt-6">
          <h2 id="restart-title" className="text-[20px] font-semibold">Start over</h2>
          <p className="mt-1 max-w-[62ch] text-[15px] text-ink-soft">
            You aren't signed in, so there's nothing to sign out of. Starting over makes this browser forget your company, sales and searches, and opens a fresh, empty GulfMix.
            {key ? " Copy your private code first if you want to come back to them." : ""}
          </p>
          <Button variant="quiet" className="mt-4" onClick={() => window.confirm("Forget this browser's company, sales and searches and start fresh?") && onStartOver()}>Start over</Button>
        </section>
      </div>
    );
  }

  return (
    <div className="max-w-3xl">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-[40px] font-semibold leading-[1.02] sm:text-[48px]">Account</h1>
          <p className="mt-3 text-[17px]">{user.name ? <>{user.name} <span className="text-ink-soft">({user.email})</span></> : user.email}</p>
        </div>
        <Button variant="quiet" onClick={onSignOut}>Sign out</Button>
      </div>
      <ErrorNote>{error}</ErrorNote>
      {onDemo && (
        <p className="mt-4 text-[14px] text-ink-soft">
          Want to show someone around?{" "}
          <button className="underline underline-offset-4 hover:text-ink" disabled={demoBusy}
            onClick={() => window.confirm("The demo opens in this browser and signs you out here. Your company stays safe in your account; sign back in any time.") && onDemo()}>
            {demoBusy ? "Opening the demo…" : "Open the demo"}
          </button>
        </p>
      )}

      <section aria-labelledby="company-title" className="mt-10">
        <h2 id="company-title" className="text-[26px] font-semibold">Company</h2>
        {company ? (
          <div className="mt-3 rounded-2xl border border-line bg-card px-6 py-5">
            <p className="text-[18px] font-medium">{company.name || "Not named yet"}</p>
            <p className="mt-1 text-[14px] text-ink-soft">
              {[typeLabel(company.business_type), company.branches?.length ? `${company.branches.length} branch${company.branches.length > 1 ? "es" : ""}` : "", company.currency, isOwner ? "You're the owner" : "Staff"].filter(Boolean).join(", ")}
            </p>
            {isOwner && <Button variant="quiet" className="mt-4 !px-4 !py-1.5 text-[14px]" onClick={onEditCompany}>Change company settings</Button>}
          </div>
        ) : (
          <div className="mt-3">
            <p className="text-[16px] text-ink-soft">You're not part of a company right now.</p>
            <Button className="mt-3" onClick={onNewCompany}>Start a new company</Button>
          </div>
        )}
        {companies?.length > 1 && (
          <label className="mt-4 flex items-center gap-2 text-[14px] text-ink-soft">
            Switch company
            <select value={key || ""} onChange={(e) => onSwitch(e.target.value)} className="rounded-full border border-line bg-card px-3 py-1.5 text-ink">
              {companies.map((c) => <option key={c.key} value={c.key}>{c.name} ({c.role})</option>)}
            </select>
          </label>
        )}
      </section>

      {user?.is_admin && (
        <section aria-labelledby="staff-title" className="mt-10 rounded-2xl border border-line bg-card p-6">
          <h2 id="staff-title" className="text-[22px] font-semibold">GulfMix staff</h2>
          <p className="mt-2 max-w-[65ch] text-[15px] text-ink-soft">Check real client reviews to measure the sentiment model and train the next version. Clients don't see this.</p>
          <button onClick={() => go && go("label")} className="mt-4 rounded-full bg-ink px-5 py-2 text-[15px] text-paper">Label reviews</button>
        </section>
      )}

      {company?.setup_done && <EmailSettings company={company} isOwner={isOwner} onChange={onCompanyChange} />}

      {company && people && (
        <section aria-labelledby="team-title" className="mt-10">
          <h2 id="team-title" className="text-[26px] font-semibold">Team</h2>
          <ul className="mt-3 divide-y divide-line border-y border-line">
            {people.members.map((m) => (
              <li key={m.id} className="flex items-center justify-between gap-3 py-3">
                <span><span className="block text-[15px] font-medium">{m.name || m.email}</span>
                  <span className="block text-[13px] text-ink-soft">{m.email}, {m.role}{m.id === people.you ? " (you)" : ""}</span></span>
                {isOwner && m.id !== people.you && <Button variant="quiet" className="!px-3 !py-1 text-[13px]" onClick={() => remove(m)}>Remove</Button>}
              </li>
            ))}
            {people.invites.map((i) => (
              <li key={`i${i.id}`} className="flex items-center justify-between gap-3 py-3">
                <span><span className="block text-[15px]">{i.email}</span><span className="block text-[13px] text-ink-soft">Invited: joins when they sign in with Google</span></span>
                {isOwner && <Button variant="quiet" className="!px-3 !py-1 text-[13px]" onClick={() => uninvite(i.id)}>Cancel invite</Button>}
              </li>
            ))}
          </ul>
          {isOwner && (
            <form onSubmit={invite} className="mt-4 flex flex-wrap gap-2">
              <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="manager@yourcompany.ae"
                aria-label="Email to invite" className="min-w-0 flex-1 rounded-full border border-line bg-card px-4 py-2 focus:border-ink focus:outline-none" />
              <Button type="submit" disabled={!email.trim()}>Invite</Button>
            </form>
          )}
        </section>
      )}

      <section className="mt-12 flex flex-wrap items-center gap-3 border-t border-line pt-6">
        {companies?.length > 0 && <Button variant="quiet" onClick={onNewCompany}>Start another company</Button>}
      </section>
    </div>
  );
}
