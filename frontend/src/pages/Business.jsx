import { useEffect, useState } from "react";
import { api, ensureWorkspace } from "../lib/api";
import { Button, ErrorNote } from "../components/ui";
import InstantAnalysis from "../components/InstantAnalysis";

const DAYS = { Mo: "Mon", Tu: "Tue", We: "Wed", Th: "Thu", Fr: "Fri", Sa: "Sat", Su: "Sun", PH: "Public holidays" };
const prettyHours = (h) => h.replace(/\b(Mo|Tu|We|Th|Fr|Sa|Su|PH)\b/g, (d) => DAYS[d]).replace(/-/g, "–").split(/\s*;\s*/);
const linkButton = "inline-flex items-center rounded-full bg-ink px-5 py-2.5 text-[15px] font-medium text-paper transition-colors hover:bg-sea";
const googleMaps = (q) => `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(q)}`;

const PLURAL = { "": "places", food: "places to eat and drink", shops: "shops", clothing: "clothing shops", hotels: "hotels", services: "service places" };
const SINGULAR = { "": "business", food: "place to eat or drink", shops: "shop", clothing: "clothing shop", hotels: "hotel", services: "service place" };

export const CATEGORIES = [
  ["", "All types"], ["food", "Food and drink"], ["shops", "Shops"], ["clothing", "Clothing"], ["hotels", "Hotels"], ["services", "Services"],
];
const WORDS = {
  food: /caf[eé]|coffee|restaurant|food|karak|tea|shawarma|burger|pizza|bakery|eat|dining/i,
  clothing: /cloth|fashion|boutique|shoe|abaya|jewel|wear|tailor/i,
  hotels: /hotel|stay|resort|hostel|apartment/i,
  services: /salon|spa|barber|clinic|dentist|laundry|gym|beauty|car wash|pharmacy/i,
  shops: /shop|store|supermarket|market|mall|electronics|perfume|grocery/i,
};

/** "cafés in JLT" -> {mode: area, area: JLT, category: food}; "Chai Spot" -> {mode: name}. */
export function readQuery(q) {
  const m = q.match(/^(.*?)\s+(?:in|near|at|around)\s+(.+)$/i);
  if (!m) return { mode: "name", text: q.trim(), category: "" };
  const category = Object.entries(WORDS).find(([, re]) => re.test(m[1]))?.[0] || "";
  return { mode: "area", text: m[2].trim(), category };
}

function mapUrl(p) {
  const d = 0.004;
  return `https://www.openstreetmap.org/export/embed.html?bbox=${[p.lon - d, p.lat - d * 0.7, p.lon + d, p.lat + d * 0.7].join(",")}&layer=mapnik&marker=${p.lat},${p.lon}`;
}

function Detail({ label, children }) {
  if (!children) return null;
  return (
    <div className="grid grid-cols-[110px_minmax(0,1fr)] gap-4 border-b border-line py-3">
      <dt className="text-[14px] text-ink-soft">{label}</dt>
      <dd className="text-[16px]">{children}</dd>
    </div>
  );
}

/** One place: details, map and instant review analysis. */
function PlaceDetails({ p, dbAvailable, autoReviews, business, aiEnabled }) {
  const [analysing, setAnalysing] = useState(false);
  useEffect(() => setAnalysing(false), [p.id]);
  const subtitle = [p.kind && p.kind[0].toUpperCase() + p.kind.slice(1), p.area].filter(Boolean).join(" in ");
  const reviewsLink = googleMaps(`${p.name} ${p.address}`);
  return (
    <div>
      <section>
        <h1 className="text-[40px] font-semibold leading-[1.02] sm:text-[56px]">{p.name}</h1>
        {p.name_ar && <p dir="rtl" lang="ar" className="mt-1 w-fit text-[22px] text-ink-soft">{p.name_ar}</p>}
        {subtitle && <p className="mt-2 text-[17px] text-ink-soft">{subtitle}</p>}
      </section>
      <div className="mt-10 grid gap-10 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
        <section aria-label="Details">
          <dl className="border-t border-line">
            <Detail label="Address">{p.address}</Detail>
            <Detail label="Type">{[p.kind, p.cuisine].filter(Boolean).join(", ")}</Detail>
            <Detail label="Phone">{p.phone && <a className="underline underline-offset-4" href={`tel:${p.phone.replace(/\s/g, "")}`}>{p.phone}</a>}</Detail>
            <Detail label="Website">{p.website && <a className="break-all underline underline-offset-4" href={p.website} target="_blank" rel="noreferrer">{p.website.replace(/^https?:\/\/(www\.)?/, "").replace(/\/$/, "")}</a>}</Detail>
            <Detail label="Instagram">{p.instagram}</Detail>
            <Detail label="Hours">{p.opening_hours && prettyHours(p.opening_hours).map((line) => <span key={line} className="block">{line}</span>)}</Detail>
          </dl>
          <div className="mt-6 flex flex-wrap gap-3">
            <a href={reviewsLink} target="_blank" rel="noreferrer" className={linkButton}>Read their reviews on Google Maps<span className="sr-only"> (opens a new tab)</span></a>
            <Button variant="quiet" onClick={() => setAnalysing(true)}>Analyse their reviews</Button>
          </div>
        </section>
        <section aria-label="Map">
          <iframe title={`Map showing ${p.name}`} src={mapUrl(p)} loading="lazy" className="h-[340px] w-full rounded-2xl border border-line bg-well" />
          <a href={p.osm_url} target="_blank" rel="noreferrer" className="mt-2 inline-block text-[13px] text-ink-soft underline underline-offset-4">See it on OpenStreetMap</a>
        </section>
      </div>
      {analysing && (
        <section aria-label={`Analysis of ${p.name}'s reviews`} className="mt-10">
          <InstantAnalysis key={p.id} name={p.name} address={p.address} autoReviews={autoReviews} dbAvailable={dbAvailable} business={business} aiEnabled={aiEnabled} />
        </section>
      )}
    </div>
  );
}

/** Search from the header: one best match for a name, or every place of a type in an area. */
export default function Business({ query, dbAvailable, autoReviews, business, aiEnabled }) {
  const initial = readQuery(query);
  const [mode, setMode] = useState(initial.mode);
  const [text, setText] = useState(initial.text);
  const [category, setCategory] = useState(initial.category);
  const [res, setRes] = useState(null);            // {places, area, attribution}
  const [picked, setPicked] = useState(null);      // place shown in detail
  const [showOthers, setShowOthers] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const q = readQuery(query);
    setMode(q.mode); setText(q.text); setCategory(q.category);
    run(q.mode, q.text, q.category);
  }, [query]);   // eslint-disable-line react-hooks/exhaustive-deps

  function remember(place) {
    if (!dbAvailable || !place) return;
    ensureWorkspace().then(() => api.addSearch(place.name, place.address || "")).catch(() => {});
  }

  async function run(m = mode, t = text, c = category) {
    if (t.trim().length < 2) return;
    setRes(null); setPicked(null); setShowOthers(false); setError("");
    try {
      const r = await api.places(t.trim(), c, m);
      setRes(r);
      if (m === "name" && r.places[0]) { setPicked(r.places[0]); remember(r.places[0]); }
    } catch (e) { setError(e.message); setRes({ places: [] }); }
  }
  const open = (p) => { setPicked(p); remember(p); window.scrollTo({ top: 0, behavior: "smooth" }); };

  const controls = (
    <form onSubmit={(e) => { e.preventDefault(); run(); }} className="flex flex-wrap items-center gap-3">
      <div role="group" aria-label="Search for" className="flex rounded-full border border-line p-0.5">
        {[["name", "A business"], ["area", "Places in an area"]].map(([id, label]) => (
          <button key={id} type="button" aria-pressed={mode === id} onClick={() => { setMode(id); run(id, text, category); }}
            className={`rounded-full px-3.5 py-1 text-[14px] ${mode === id ? "bg-ink text-paper" : "text-ink-soft hover:text-ink"}`}>{label}</button>
        ))}
      </div>
      <input value={text} onChange={(e) => setText(e.target.value)} aria-label={mode === "area" ? "Area" : "Business name"}
        placeholder={mode === "area" ? "Area, e.g. JLT or Al Barsha" : "Business name, e.g. Chai Spot"}
        className="w-64 rounded-full border border-line bg-card px-4 py-1.5 text-[15px] focus:border-ink focus:outline-none" />
      <Button type="submit" className="!px-4 !py-1.5 text-[14px]">Search</Button>
      <div role="group" aria-label="Type of business" className="flex flex-wrap gap-1.5">
        {CATEGORIES.map(([id, label]) => (
          <button key={id || "all"} type="button" aria-pressed={category === id} onClick={() => { setCategory(id); run(mode, text, id); }}
            className={`rounded-full px-3 py-1 text-[13px] ${category === id ? "bg-ink text-paper" : "border border-line text-ink-soft hover:text-ink"}`}>{label}</button>
        ))}
      </div>
    </form>
  );

  const others = (res?.places || []).filter((p) => p !== picked);


  return (
    <div>
      {controls}
      <ErrorNote>{error}</ErrorNote>
      <div className="mt-10">
        {!res && !error && <p className="text-[17px] text-ink-soft">Searching…</p>}

        {res && picked && (
          <PlaceDetails p={picked} dbAvailable={dbAvailable} autoReviews={autoReviews} business={business} aiEnabled={aiEnabled} />
        )}

        {res && mode === "name" && !picked && (
          <section className="max-w-3xl">
            <h1 className="text-[40px] font-semibold leading-[1.05]">{text}</h1>
            <p className="mt-3 max-w-[60ch] text-[17px] text-ink-soft">
              OpenStreetMap doesn't list a {SINGULAR[category] || "business"} called "{text}" in the UAE. Check the spelling, try "All types", or find it on Google Maps.
            </p>
            <a href={googleMaps(`${text} Dubai`)} target="_blank" rel="noreferrer" className={`${linkButton} mt-6`}>Find it on Google Maps<span className="sr-only"> (opens a new tab)</span></a>
          </section>
        )}

        {res && mode === "name" && picked && others.length > 0 && (
          <section className="mt-12">
            <button onClick={() => setShowOthers(!showOthers)} aria-expanded={showOthers} className="text-[15px] text-ink-soft underline underline-offset-4 hover:text-ink">
              {showOthers ? "Hide other matches" : `Not this one? ${others.length} other match${others.length > 1 ? "es" : ""}`}
            </button>
            {showOthers && (
              <ul className="mt-3 divide-y divide-line border-y border-line">
                {others.map((x) => (
                  <li key={x.id}>
                    <button onClick={() => open(x)} className="flex w-full flex-wrap items-baseline justify-between gap-x-6 gap-y-1 py-3 text-left hover:text-sea">
                      <span className="text-[16px] font-medium">{x.name}</span><span className="text-[14px] text-ink-soft">{x.address}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}

        {res && mode === "area" && (
          <section className={picked ? "mt-14" : ""} aria-labelledby="area-title">
            <h2 id="area-title" className={picked ? "text-[26px] font-semibold" : "text-[40px] font-semibold leading-[1.05]"}>
              {res.places.length} {PLURAL[category] || "places"} in {res.area?.name || text}
            </h2>
            {!res.area && <p className="mt-3 text-[17px] text-ink-soft">Couldn't find an area called "{text}" in the UAE. Try a nearby landmark or district name.</p>}
            {res.area && !res.places.length && <p className="mt-3 text-[17px] text-ink-soft">No {PLURAL[category] || "places"} with names are on the map there yet. Try another type or a nearby area.</p>}
            <ul className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {res.places.map((x) => (
                <li key={x.id}>
                  <button onClick={() => open(x)} aria-current={picked?.id === x.id ? "true" : undefined}
                    className={`h-full w-full rounded-xl border px-4 py-3 text-left hover:border-ink ${picked?.id === x.id ? "border-sea" : "border-line"} bg-card`}>
                    <span className="block text-[16px] font-medium">{x.name}</span>
                    <span className="block text-[13px] capitalize text-ink-soft">{[x.kind, x.cuisine].filter(Boolean).join(", ")}</span>
                    {x.address && <span className="mt-1 block truncate text-[13px] text-ink-soft">{x.address}</span>}
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )}

        {res?.attribution && <p className="mt-10 text-[13px] text-ink-soft">{res.attribution}</p>}
      </div>
    </div>
  );
}
