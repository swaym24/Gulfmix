import { useRef, useState } from "react";
import { api, ensureWorkspace } from "../lib/api";
import { BUSINESS_TYPES } from "../lib/company";
import { Button, ErrorNote } from "../components/ui";
import EmailSignIn from "../components/EmailSignIn";
import GoogleSignIn from "../components/GoogleSignIn";
import ManualSales from "../components/ManualSales";
import BookingsSetup from "../components/BookingsSetup";
import GoogleLink from "../components/GoogleLink";

const CURRENCIES = ["AED", "USD", "INR"];

/**
 * A short setup for a new company: name and type, branches, where reviews come from, competitors, team.
 * Also used later from Account to change the same settings.
 */
export default function Setup({ company, signedIn, isOwner = true, autoReviews, onDone, editing = false,
  signInReady, onSignIn, onSignedIn, theme, foodicsAvailable, onDemo, demoBusy }) {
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
  const [bookings, setBookings] = useState(company?.bookings ?? false);
  const [salesNote, setSalesNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const fileRef = useRef(null);

  const withReviews = type !== "private";
  // signing in is the first step: a company and its data always belong to an account
  const steps = [...(signedIn ? [] : ["Sign in"]), "Your company", "Branches", ...(withReviews ? ["Reviews"] : []), "Sales",
    ...(bookings ? ["Appointments"] : []), "Competitors", "Team"];
  const optional = { Sales: true, Appointments: true, Competitors: true, Team: true };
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
    if (last) { finish(); return; }
    // save the company before the sales and appointments steps, which need its branches
    if (current === "Branches" || (current === "Reviews" && ["Sales", "Appointments"].includes(steps[step + 1]))) saveDraft().then((ok) => ok && setStep(step + 1));
    else setStep(step + 1);
  }

  const profile = () => ({
    name: name.trim(), business_type: type, currency, bookings,
    branches: branches.filter((b) => b.name.trim()), review_sources: withReviews ? sources : [],
  });
  async function saveDraft() {
    setBusy(true);
    try { await ensureWorkspace(name.trim()); await api.patchCompany(profile()); return true; }
    catch (e) { setError(e.message); return false; } finally { setBusy(false); }
  }
  async function uploadSales(file) {
    if (!file) return;
    setBusy(true); setError(""); setSalesNote("");
    try {
      const r = await api.salesUpload(file, currency);
      setSalesNote(`Saved ${r.saved} days of sales (${r.first_day} to ${r.last_day}).`);
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  async function connectFoodics() {
    try { await saveDraft(); const { url } = await api.foodicsConnect(); window.location.href = url; } catch (e) { setError(e.message); }
  }

  async function finish() {
    setBusy(true); setError("");
    try {
      await ensureWorkspace(name.trim());
      const saved = await api.patchCompany({ ...profile(), setup_done: true });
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
            {i + 1}. {s}{optional[s] ? " (optional)" : ""}
          </li>
        ))}
      </ol>

      <div className="mt-8 rounded-2xl border border-line bg-card p-6 sm:p-8">
        {current === "Sign in" && (
          <div className="max-w-md">
            <h2 className="text-[22px] font-semibold">First, sign in</h2>
            <p className="mt-1 text-[15px] text-ink-soft">Your company, reviews and sales are saved to your account, so they're safe and on every device. You can invite your team later.</p>
            <div className="mt-5"><EmailSignIn onSignedIn={onSignedIn} /></div>
            {signInReady && (<><p className="my-5 text-[14px] text-ink-soft">or</p><GoogleSignIn onCredential={onSignIn} theme={theme} /></>)}
      {onDemo && (
        <div className="mt-8 border-t border-line pt-6">
          <h2 className="text-[18px] font-semibold">Just looking?</h2>
          <p className="mt-1 text-[15px] text-ink-soft">Open a demo café and salon with sample sales, reviews and bookings, and a guided tour of every page. No account needed.</p>
          <Button variant="quiet" className="mt-3" onClick={onDemo} disabled={demoBusy}>{demoBusy ? "Opening the demo… (a few seconds)" : "Try the demo"}</Button>
        </div>
      )}
          </div>
        )}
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
            <label className="flex cursor-pointer items-start gap-3">
              <input type="checkbox" checked={bookings} onChange={(e) => setBookings(e.target.checked)} className="mt-1 h-4 w-4 accent-[var(--color-sea)]" />
              <span><span className="block text-[15px] font-medium">We take appointments or bookings</span>
                <span className="block text-[13px] text-ink-soft">Salons, clinics, spas, hotels, table bookings. GulfMix adds an Appointments page with no-show predictions.</span></span>
            </label>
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
            {sources.includes("google") && autoReviews && (
              <div className="mt-6">
                <h3 className="text-[16px] font-medium">Find each branch on Google</h3>
                <p className="mb-3 mt-1 text-[13px] text-ink-soft">Its reviews come in now, and the newest ones are added every week.</p>
                <GoogleLink company={{ ...company, name, branches: branches.filter((b) => b.name.trim()) }} autoReviews={autoReviews} />
              </div>
            )}
          </fieldset>
        )}

        {current === "Sales" && (
          <div>
            <p className="text-[15px] text-ink-soft">
              Add your past sales now and GulfMix shows your trend, forecasts the next two years and links sales to reviews.
              Optional: without sales you still get reviews, the weekly report and competitors.
            </p>
            <div className="mt-5 grid gap-3 sm:grid-cols-2">
              <div className="rounded-xl border border-line p-4">
                <h3 className="text-[16px] font-medium">Upload a sales file</h3>
                <p className="mt-1 text-[13px] text-ink-soft">Any POS export with a date and a sales column. More history means better forecasts: a year or more is ideal.</p>
                <input ref={fileRef} type="file" accept=".csv,text/csv" className="sr-only" onChange={(e) => { uploadSales(e.target.files[0]); e.target.value = ""; }} />
                <Button className="mt-3 !px-4 !py-1.5 text-[14px]" onClick={() => fileRef.current?.click()} disabled={busy}>{busy ? "Reading…" : "Choose CSV file"}</Button>
              </div>
              <div className="rounded-xl border border-line p-4">
                <h3 className="text-[16px] font-medium">Connect Foodics</h3>
                <p className="mt-1 text-[13px] text-ink-soft">Daily sales for every branch update by themselves.</p>
                {foodicsAvailable ? <Button variant="quiet" className="mt-3 !px-4 !py-1.5 text-[14px]" onClick={connectFoodics}>Connect Foodics</Button>
                  : <p className="mt-3 text-[13px] text-ink-soft">Coming soon.</p>}
              </div>
            </div>
            <details className="mt-3 rounded-xl border border-line p-4">
              <summary className="cursor-pointer text-[16px] font-medium">No POS system? Type in daily totals</summary>
              <ManualSales company={{ ...company, name, currency, branches: branches.filter((b) => b.name.trim()) }} compact onSaved={() => setSalesNote("Saved. Add as many days as you like.")} />
            </details>
            {salesNote && <p className="mt-3 text-[15px] text-sea">{salesNote}</p>}
          </div>
        )}

        {current === "Appointments" && <BookingsSetup branches={branches.filter((b) => b.name.trim()).map((b) => b.name)} />}

        {current === "Competitors" && (
          <div>
            <p className="text-[15px] text-ink-soft">Optional: skip this if you don't want to track competitors. You can add them any time from the search box.</p>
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

        {current === "Team" && signedIn && (
          <div>
            <p className="text-[15px] text-ink-soft">Optional. People you invite sign in with this email (a code or Google) and see the same company.</p>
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
          {current !== "Sign in" && <Button onClick={next} disabled={busy}>{busy ? "Saving…" : last ? (editing ? "Save" : "Finish") : "Next"}</Button>}
          {optional[current] && !last && <Button variant="quiet" onClick={() => { setError(""); setStep(step + 1); }}>Skip</Button>}
          {optional[current] && last && !editing && <Button variant="quiet" onClick={finish} disabled={busy}>Skip and finish</Button>}
        </div>
      </div>
    </div>
  );
}
