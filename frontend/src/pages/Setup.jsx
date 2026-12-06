import { useState } from "react";
import { api, ensureWorkspace } from "../lib/api";
import { BUSINESS_TYPES } from "../lib/company";
import { Button, ErrorNote } from "../components/ui";

const CURRENCIES = ["AED", "USD", "INR"];

/**
 * A short setup for a new company: name and type, branches, where reviews come from, competitors, team.
 * Also used later from Account to change the same settings.
 */
export default function Setup({ company, signedIn, isOwner = true, autoReviews, onDone, editing = false }) {
  const [step, setStep] = useState(0);
  const [name, setName] = useState(company?.name || "");
  const [type, setType] = useState(company?.business_type || "");
  const [currency, setCurrency] = useState(company?.currency || "AED");
  const [branches, setBranches] = useState(company?.branches?.length ? company.branches : [{ name: "", area: "" }]);
  const [sources, setSources] = useState(company?.review_sources?.length ? company.review_sources : ["google"]);
  const [compQuery, setCompQuery] = useState("");
  const [compResults, setCompResults] = useState(null);
  const [competitors, setCompetitors] = useState([]);
  const [email, setEmail] = useState("");
  const [invited, setInvited] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const withReviews = type !== "private";
  const steps = ["Your company", "Branches", ...(withReviews ? ["Reviews"] : []), "Competitors", ...(signedIn ? ["Team"] : [])];
  const current = steps[step];
  const last = step === steps.length - 1;

  function next() {
    setError("");
    if (current === "Your company") {
      if (!name.trim()) { setError("Type your company's name."); return; }
      if (!type) { setError("Choose what kind of business it is."); return; }
    }
    if (current === "Branches" && !branches.some((b) => b.name.trim())) {
      setError("Add at least one branch or location. A single shop counts as one."); return;
    }
    if (last) finish(); else setStep(step + 1);
  }

  async function finish() {
    setBusy(true); setError("");
    try {
      await ensureWorkspace(name.trim());
      const saved = await api.patchCompany({
        name: name.trim(), business_type: type, currency,
        branches: branches.filter((b) => b.name.trim()), review_sources: withReviews ? sources : [], setup_done: true,
      });
      onDone(saved);
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }

  async function findCompetitor(e) {
    e.preventDefault();
    if (compQuery.trim().length < 2) return;
    setBusy(true); setError("");
    try { setCompResults((await api.places(compQuery.trim(), "", "name")).places.slice(0, 5)); }
    catch (err) { setError(err.message); } finally { setBusy(false); }
  }
  async function addCompetitor(p) {
    try {
      await ensureWorkspace(name.trim());
      await api.addSearch(p.name, p.address || "");
      setCompetitors((c) => [...c, p.name]); setCompResults(null); setCompQuery("");
    } catch (err) { setError(err.message); }
  }
  async function invite(e) {
    e.preventDefault();
    setError("");
    try { await api.invite(email.trim()); setInvited((x) => [...x, email.trim().toLowerCase()]); setEmail(""); }
    catch (err) { setError(err.message); }
  }

  if (!isOwner) {
    return <p className="text-[17px] text-ink-soft">Only the company owner can change these settings.</p>;
  }
  const field = "w-full rounded-xl border border-line bg-paper px-4 py-2.5 text-[16px] focus:border-ink focus:outline-none";

  return (
    <div className="max-w-3xl">
      <h1 className="text-[40px] font-semibold leading-[1.02] sm:text-[48px]">{editing ? "Company settings" : "Set up GulfMix for your company"}</h1>
      <ol className="mt-5 flex flex-wrap gap-x-5 gap-y-2 text-[14px]" aria-label="Setup steps">
        {steps.map((s, i) => (
          <li key={s} aria-current={i === step ? "step" : undefined}
            className={i === step ? "font-medium text-ink" : i < step ? "text-sea" : "text-ink-soft"}>
            {i + 1}. {s}
          </li>
        ))}
      </ol>

      <div className="mt-8 rounded-2xl border border-line bg-card p-6 sm:p-8">
        {current === "Your company" && (
          <div className="space-y-6">
            <label className="block">
              <span className="text-[15px] font-medium">Company name</span>
              <input value={name} onChange={(e) => { setName(e.target.value); setError(""); }} placeholder="Karak House" className={`mt-2 ${field}`} autoFocus />
            </label>
            <fieldset>
              <legend className="text-[15px] font-medium">What kind of business is it?</legend>
              <div className="mt-3 grid gap-2 sm:grid-cols-2">
                {BUSINESS_TYPES.map((t) => (
                  <label key={t.id} className={`cursor-pointer rounded-xl border px-4 py-3 has-[:focus-visible]:outline-3 has-[:focus-visible]:outline-sea ${type === t.id ? "border-ink bg-paper" : "border-line hover:border-ink-soft"}`}>
                    <input type="radio" name="type" value={t.id} checked={type === t.id} onChange={() => { setType(t.id); setError(""); }} className="sr-only" />
                    <span className="block text-[15px] font-medium">{t.label}</span>
                    <span className="block text-[13px] text-ink-soft">{t.hint}</span>
                  </label>
                ))}
              </div>
            </fieldset>
            <label className="flex items-center gap-3">
              <span className="text-[15px] font-medium">Your sales are in</span>
              <select value={currency} onChange={(e) => setCurrency(e.target.value)} className="rounded-full border border-line bg-paper px-3 py-1.5">
                {CURRENCIES.map((c) => <option key={c}>{c}</option>)}
              </select>
            </label>
          </div>
        )}

        {current === "Branches" && (
          <div>
            <p className="text-[15px] text-ink-soft">One row per branch. The area helps GulfMix find each branch's Google reviews.</p>
            <ul className="mt-4 space-y-2">
              {branches.map((b, i) => (
                <li key={i} className="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto] gap-2">
                  <input value={b.name} onChange={(e) => setBranches(branches.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)))}
                    placeholder={i === 0 ? "Branch name, e.g. JLT" : "Branch name"} aria-label={`Branch ${i + 1} name`} className={field} />
                  <input value={b.area} onChange={(e) => setBranches(branches.map((x, j) => (j === i ? { ...x, area: e.target.value } : x)))}
                    placeholder="Area, e.g. Cluster D, JLT" aria-label={`Branch ${i + 1} area`} className={field} />
                  <Button variant="quiet" className="!px-3" aria-label={`Remove branch ${i + 1}`} disabled={branches.length === 1}
                    onClick={() => setBranches(branches.filter((_, j) => j !== i))}>Remove</Button>
                </li>
              ))}
            </ul>
            <Button variant="quiet" className="mt-3" onClick={() => setBranches([...branches, { name: "", area: "" }])}>Add a branch</Button>
          </div>
        )}

        {current === "Reviews" && (
          <fieldset>
            <legend className="text-[15px] font-medium">Where do your customers leave reviews?</legend>
            <div className="mt-3 space-y-2">
              {[["google", "Google", autoReviews ? "GulfMix gets them for you, for every branch." : "Automatic once the review service is switched on."],
                ["apps", "Delivery apps, booking sites or Instagram", "Upload an export or paste them on the Reviews tab."]].map(([id, label, hint]) => (
                <label key={id} className="flex cursor-pointer items-start gap-3 rounded-xl border border-line px-4 py-3">
                  <input type="checkbox" checked={sources.includes(id)} className="mt-1 h-4 w-4 accent-[var(--color-sea)]"
                    onChange={(e) => setSources(e.target.checked ? [...sources, id] : sources.filter((x) => x !== id))} />
                  <span><span className="block text-[15px] font-medium">{label}</span><span className="block text-[13px] text-ink-soft">{hint}</span></span>
                </label>
              ))}
            </div>
          </fieldset>
        )}

        {current === "Competitors" && (
          <div>
            <p className="text-[15px] text-ink-soft">Optional. Businesses you want to compare with. You can add more later from the search box.</p>
            <form onSubmit={findCompetitor} className="mt-4 flex gap-2">
              <input value={compQuery} onChange={(e) => setCompQuery(e.target.value)} placeholder="Competitor's name, e.g. Chai Spot"
                aria-label="Competitor's name" className={field} />
              <Button type="submit" disabled={busy}>Find</Button>
            </form>
            {compResults && (
              <ul className="mt-3 divide-y divide-line border-y border-line">
                {compResults.length ? compResults.map((p) => (
                  <li key={p.id} className="flex items-center justify-between gap-3 py-2.5">
                    <span className="min-w-0"><span className="block text-[15px] font-medium">{p.name}</span><span className="block truncate text-[13px] text-ink-soft">{p.address}</span></span>
                    <Button variant="quiet" className="!px-3 !py-1 text-[13px]" onClick={() => addCompetitor(p)}>Add</Button>
                  </li>
                )) : (
                  <li className="flex items-center justify-between gap-3 py-2.5 text-[15px]">
                    Not found on the map. Add it by name anyway?
                    <Button variant="quiet" className="!px-3 !py-1 text-[13px]" onClick={() => addCompetitor({ name: compQuery.trim(), address: "" })}>Add</Button>
                  </li>
                )}
              </ul>
            )}
            {competitors.length > 0 && <p className="mt-3 text-[15px]">Added: {competitors.join(", ")}</p>}
          </div>
        )}

        {current === "Team" && (
          <div>
            <p className="text-[15px] text-ink-soft">Optional. People you invite sign in with Google using this email and see the same company.</p>
            <form onSubmit={invite} className="mt-4 flex gap-2">
              <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="manager@yourcompany.ae"
                aria-label="Email to invite" className={field} />
              <Button type="submit" disabled={!email.trim()}>Invite</Button>
            </form>
            {invited.length > 0 && <p className="mt-3 text-[15px]">Invited: {invited.join(", ")}</p>}
          </div>
        )}

        <ErrorNote>{error}</ErrorNote>
        <div className="mt-8 flex flex-wrap gap-3">
          {step > 0 && <Button variant="quiet" onClick={() => { setError(""); setStep(step - 1); }}>Back</Button>}
          <Button onClick={next} disabled={busy}>{busy ? "Saving…" : last ? (editing ? "Save" : "Finish") : "Next"}</Button>
        </div>
      </div>
    </div>
  );
}
