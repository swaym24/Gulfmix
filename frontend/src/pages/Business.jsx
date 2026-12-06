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

/** Search from the header, like Google: one box for names, types of place and areas. */
export default function Business({ query, dbAvailable, autoReviews, business, aiEnabled }) {
  const [text, setText] = useState(query);
  const [category, setCategory] = useState("");
  const [res, setRes] = useState(null);            // {places, area, category, attribution}
  const [picked, setPicked] = useState(null);      // place shown in detail
  const [error, setError] = useState("");

  useEffect(() => { setText(query); setCategory(""); run(query, ""); }, [query]);   // eslint-disable-line react-hooks/exhaustive-deps

  function remember(place) {
    if (!dbAvailable || !place) return;
    ensureWorkspace().then(() => api.addSearch(place.name, place.address || "")).catch(() => {});
  }

  async function run(t = text, c = category) {
    if (t.trim().length < 2) return;
    setRes(null); setPicked(null); setError("");
    try {
      const r = await api.places(t.trim(), c, "smart");
      setRes(r);
      const top = r.places[0];
      const word = t.trim().toLowerCase();
      // a business name: open the best match straight away, the rest stay listed below
      if (top && !r.area && top.name.toLowerCase().startsWith(word)) { setPicked(top); remember(top); }
    } catch (e) { setError(e.message); setRes({ places: [] }); }
  }
  const open = (p) => { setPicked(p); remember(p); window.scrollTo({ top: 0, behavior: "smooth" }); };

  const controls = (
    <form onSubmit={(e) => { e.preventDefault(); run(); }} className="flex flex-wrap items-center gap-3">
      <input value={text} onChange={(e) => setText(e.target.value)} aria-label="Search businesses and areas"
        placeholder="A name, a type or an area: Chai Spot, burger, barsha, cafés in JLT"
        className="w-full max-w-md rounded-full border border-line bg-card px-4 py-1.5 text-[15px] focus:border-ink focus:outline-none" />
      <Button type="submit" className="!px-4 !py-1.5 text-[14px]">Search</Button>
      <div role="group" aria-label="Type of business" className="flex flex-wrap gap-1.5">
        {CATEGORIES.map(([id, label]) => (
          <button key={id || "all"} type="button" aria-pressed={category === id} onClick={() => { setCategory(id); run(text, id); }}
            className={`rounded-full px-3 py-1 text-[13px] ${category === id ? "bg-ink text-paper" : "border border-line text-ink-soft hover:text-ink"}`}>{label}</button>
        ))}
      </div>
    </form>
  );

  const list = (res?.places || []).filter((p) => p !== picked);
  const kind = PLURAL[category || res?.category || ""] || "places";
  const heading = res?.area ? `${res.places.length} ${kind} in ${res.area.name}` : picked ? "Related places" : `${res?.places.length || 0} results for "${query}"`;

  return (
    <div>
      {controls}
      <ErrorNote>{error}</ErrorNote>
      <div className="mt-10">
        {!res && !error && <p className="text-[17px] text-ink-soft">Searching OpenStreetMap… this usually takes a second or two.</p>}

        {res && picked && (
          <PlaceDetails p={picked} dbAvailable={dbAvailable} autoReviews={autoReviews} business={business} aiEnabled={aiEnabled} />
        )}

        {res && !res.places.length && !error && (
          <section className="max-w-3xl">
            <h1 className="text-[40px] font-semibold leading-[1.05]">{query}</h1>
            <p className="mt-3 max-w-[60ch] text-[17px] text-ink-soft">
              Nothing on OpenStreetMap matches "{query}"{category ? ` as a ${SINGULAR[category]}` : ""}. Check the spelling, try "All types", try a nearby area, or look on Google Maps.
            </p>
            <a href={googleMaps(`${query} Dubai`)} target="_blank" rel="noreferrer" className={`${linkButton} mt-6`}>Look on Google Maps<span className="sr-only"> (opens a new tab)</span></a>
          </section>
        )}

        {res && list.length > 0 && (
          <section className={picked ? "mt-14" : ""} aria-labelledby="results-title">
            <h2 id="results-title" className={picked ? "text-[26px] font-semibold" : "text-[40px] font-semibold leading-[1.05]"}>{heading}</h2>
            <ul className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {list.map((x) => (
                <li key={x.id}>
                  <button onClick={() => open(x)}
                    className="h-full w-full rounded-xl border border-line bg-card px-4 py-3 text-left hover:border-ink">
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
