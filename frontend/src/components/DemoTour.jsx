import { useEffect } from "react";

// One stop at a time: where to look, and what's special about it.
export const TOUR = [
  { tab: "overview", title: "Overview",
    text: "This is the demo café's home page. In one line you see how many reviews were negative this month, who is still waiting for a reply, the main complaint, and sales for the last 4 weeks." },
  { tab: "reviews", title: "Reviews",
    text: "Every review the café got, in English, Arabic or Arabizi. GulfMix's own model reads each one, says if it's positive or negative and what it's about. Filter to the unhappy ones and tick them off when you've replied." },
  { tab: "report", title: "Weekly report",
    text: "Last week in one page: sales against the week before and the same week last year, day by day, the recent weeks, and a summary in words. This is what an owner reads every Monday." },
  { tab: "bookings", title: "Appointments",
    text: "For salons, clinics and anything with bookings: how many came, didn't come or cancelled, week by week, and how many appointments are coming." },
  { tab: "bookings", anchor: "risk-title", title: "Likely no-shows",
    text: "A machine-learning model gives every upcoming booking a chance of not turning up, with the reason (missed before, booked weeks ahead). Call or ask for a deposit from the high-risk ones. Open \"How good is this model?\" to see it tested." },
  { tab: "insights", view: "sales", title: "Insights: your sales",
    text: "Sales next to reviews. The top row has the last 12 months and the forecast for the next two years, made by a LightGBM model that knows Ramadan, Eid, UAE holidays and paydays." },
  { tab: "insights", view: "sales", anchor: "targets-title", title: "Monthly targets",
    text: "Set a sales target for the month, for the whole company or one branch. The bar shows sales so far and where the month is heading, and how much a day you need from here." },
  { tab: "insights", view: "sales", anchor: "pace-title", title: "If sales keep this pace",
    text: "A quick \"what if nothing changes\" view: where sales get to in 1, 3, 6 and 12 months at the current growth. It works from just 3 weeks of uploaded sales." },
  { tab: "insights", view: "sales", anchor: "chart-title", title: "Sales and complaints",
    text: "Weekly sales as a line, the share of negative reviews as bars, and the forecast dashed. Use Sales / Complaints / Both under the chart to look at one at a time. Hover for a week's numbers." },
  { tab: "insights", view: "sales", anchor: "cost-title", title: "What complaints cost",
    text: "A regression estimates how much sales drop when complaints about one topic rise, and what that costs a year. It only shows a number when it can measure one reliably: with about one review a day, like this demo café, it says so instead of guessing." },
  { tab: "insights", view: "sales", anchor: "unusual-title", title: "Unusual days",
    text: "Anomaly detection: days when sales were far from what the model expected, with what else happened (a big order at JLT, complaints at Marina)." },
  { tab: "insights", view: "sales", anchor: "products-title", title: "Products",
    text: "If your till export has an item column, you see which products bring in most of the money and which are rising or falling. In the demo, mint lemonade is taking off and the burger is dropping at Dubai Marina." },
  { tab: "insights", view: "sales", anchor: "branches-title", title: "Where to act first",
    text: "Each branch against last year and against the other branches. Falling sales plus rising complaints come first." },
  { tab: "insights", view: "competitors", title: "Insights: competitors",
    text: "Businesses you looked up, compared with yours: how customers feel and what they complain about. Search any place in the box at the top right, then \"Analyse their reviews\"." },
  { tab: "insights", view: "models", title: "Insights: models",
    text: "Every model behind the numbers: what it does, how it was tested, and how it's doing on this company's data." },
  { tab: null, title: "That's the tour",
    text: "Once you sign in you can download everything as Excel or the weekly report as a PDF, and get the weekly report and alerts by email (Account page). Search a place at the top right (try \"barsha\" or \"Chai Spot\"), or sign in to set up your own company. Your own sales and reviews replace the demo data." },
];

/** The guided demo: a small card in the corner that moves you through the site one stop at a time. */
export default function DemoTour({ step, setStep, go, onEnd, onSignIn }) {
  const s = TOUR[step];

  useEffect(() => {
    if (!s) return;
    if (s.tab) go(s.tab, s.view);
    let tries = 0, el = null, timer;
    const find = () => {
      el = s.anchor ? document.getElementById(s.anchor) : null;
      if (s.anchor && !el && tries++ < 25) { timer = setTimeout(find, 300); return; }   // pages load their data first
      if (el) {
        el.scrollIntoView({ behavior: "smooth", block: "start" });
        el.classList.add("tour-spot");
      } else {
        window.scrollTo({ top: 0, behavior: "smooth" });
      }
    };
    timer = setTimeout(find, 250);
    return () => { clearTimeout(timer); el?.classList.remove("tour-spot"); };
  }, [step]);   // eslint-disable-line react-hooks/exhaustive-deps

  if (!s) return null;
  const last = step === TOUR.length - 1;
  return (
    <aside aria-label="Demo tour" aria-live="polite"
      className="fixed bottom-4 right-4 z-50 w-[min(380px,calc(100vw-2rem))] rounded-2xl border border-line bg-card p-5 shadow-2xl">
      <p className="text-[13px] text-ink-soft">Demo tour, {step + 1} of {TOUR.length}</p>
      <h2 className="mt-1 text-[20px] font-semibold">{s.title}</h2>
      <p className="mt-2 text-[15px] leading-relaxed">{s.text}</p>
      <div className="mt-4 flex flex-wrap items-center gap-2">
        {step > 0 && <button onClick={() => setStep(step - 1)} className="rounded-full border border-line px-4 py-1.5 text-[14px] hover:border-ink">Back</button>}
        {!last && <button onClick={() => setStep(step + 1)} className="rounded-full bg-ink px-4 py-1.5 text-[14px] text-paper hover:bg-sea">Next</button>}
        {last && <button onClick={onSignIn} className="rounded-full bg-ink px-4 py-1.5 text-[14px] text-paper hover:bg-sea">Sign in</button>}
        <button onClick={onEnd} className="ml-auto text-[14px] text-ink-soft underline underline-offset-4 hover:text-ink">{last ? "Close" : "Close tour"}</button>
      </div>
    </aside>
  );
}
