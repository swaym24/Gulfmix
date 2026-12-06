import { useState } from "react";

const SOURCES = [
  {
    id: "google",
    label: "Google reviews",
    note: "Google has no download button for reviews. Its free data export (Google Takeout) gives you a file called reviews.json, which you can upload here as it is.",
    steps: [
      <>Go to <a className="underline" href="https://takeout.google.com" target="_blank" rel="noreferrer">takeout.google.com</a>, signed in with the Google account that manages your business.</>,
      <>Click <b>Deselect all</b>, then tick only <b>Google Business Profile</b>. Not "Maps (your places)": that one holds reviews you wrote yourself.</>,
      <>Click <b>Next step</b>, then <b>Create export</b>. Google emails you when it's ready, usually within minutes.</>,
      <>Download the zip and open it: Google Business Profile, then your account folder, then your location folder. Find <b>reviews.json</b>.</>,
      <>Upload <b>reviews.json</b> here with <b>Choose file</b>.</>,
    ],
  },
  {
    id: "apps",
    label: "Delivery apps, Instagram, WhatsApp",
    note: "If your partner dashboard has an Export button, export as CSV and upload it. If not, copy and paste works everywhere.",
    steps: [
      <>Open your reviews or comments: your Talabat, Deliveroo, Noon or Careem partner dashboard, your Instagram posts, or WhatsApp.</>,
      <>Select the review texts and copy them (<b>Cmd + C</b> on Mac, <b>Ctrl + C</b> on Windows).</>,
      <>Paste them into the <b>Paste reviews</b> box here. Put each review on its own line.</>,
      <>Click <b>Analyse pasted reviews</b>.</>,
    ],
  },
  {
    id: "sheet",
    label: "Excel or Google Sheets",
    note: "Already keeping reviews in a spreadsheet? Save it as CSV.",
    steps: [
      <>Download our <b>template</b>, or open your own sheet.</>,
      <>Make sure the column with the reviews is titled <b>review</b> in the first row.</>,
      <>Put one review per row under it. Other columns (date, rating) can stay.</>,
      <>Excel: <b>File, Save As, CSV UTF-8</b>. Google Sheets: <b>File, Download, CSV</b>.</>,
      <>Upload the CSV file here with <b>Choose file</b>.</>,
    ],
  },
];

export default function ImportGuide({ onTemplate }) {
  const [open, setOpen] = useState(false);
  const [source, setSource] = useState("google");
  const s = SOURCES.find((x) => x.id === source);

  return (
    <div className={open ? "order-last w-full" : ""}>
      <button
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        className="text-[14px] text-ink-soft underline decoration-line underline-offset-4 hover:text-ink"
      >
        {open ? "Hide the steps" : "Where do I get my reviews?"}
      </button>
      {open && (
        <div className="mt-3 rounded-2xl border border-line bg-card px-6 pb-6 pt-5">
          <div role="tablist" className="flex flex-wrap gap-2">
            {SOURCES.map((x) => (
              <button
                key={x.id}
                role="tab"
                aria-selected={source === x.id}
                onClick={() => setSource(x.id)}
                className={`rounded-full px-4 py-1.5 text-[14px] ${source === x.id ? "bg-ink text-paper" : "border border-line text-ink-soft hover:text-ink"}`}
              >
                {x.label}
              </button>
            ))}
          </div>
          <p className="mt-4 max-w-[70ch] text-[15px] text-ink-soft">{s.note}</p>
          <ol className="mt-4 max-w-[70ch] list-decimal space-y-2 pl-6 text-[15px] leading-relaxed marker:text-sea">
            {s.steps.map((step, i) => <li key={i}>{step}</li>)}
          </ol>
          {source === "sheet" && onTemplate && (
            <button onClick={onTemplate} className="mt-4 rounded-full border border-line px-4 py-1.5 text-[14px] hover:border-ink">Download template</button>
          )}
        </div>
      )}
    </div>
  );
}
