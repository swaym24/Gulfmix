import { useEffect, useState } from "react";
import { api, getWorkspaceKey } from "../lib/api";

/** Every model GulfMix runs, what it does, how it was checked, and how it's doing on this company's data. */
export default function Models({ health, company, isAdmin }) {
  const [sales, setSales] = useState(null);
  const [ml, setMl] = useState(null);
  const [bookings, setBookings] = useState(null);
  const [checked, setChecked] = useState(null);
  const [dlError, setDlError] = useState("");

  useEffect(() => {
    if (!getWorkspaceKey()) return;
    api.salesDashboard("AED").then(setSales).catch(() => setSales({}));
    api.salesML("AED").then(setMl).catch(() => setMl({}));
    if (company?.bookings) api.bookingsDashboard("AED").then(setBookings).catch(() => setBookings({}));
    if (isAdmin) api.checkedStats().then(setChecked).catch(() => setChecked(null));
  }, [company?.bookings, isAdmin]);

  const fc = sales?.forecast, cc = ml?.complaints, un = ml?.unusual, ns = bookings?.model, tm = health?.topic_model;
  const status = (ok, text) => ({ ok, text });
  const models = [
    {
      name: "Sentiment", kind: "Fine-tuned transformer (XLM-RoBERTa), exported to ONNX",
      job: "Reads each review in English, Arabic, Arabizi or a mix and says negative, neutral or positive.",
      checked: "Trained in GulfMix.ipynb on Gulf reviews plus public Arabic, Arabizi and English sets; tested on human-written Gulf reviews it never saw.",
      here: health?.model_ready === false ? status(false, "Starting up, ready in a minute.")
        : status(true, health?.demo_mode ? "Reading every review with GulfMix's Gulf Arabic and Arabizi dictionary." : "Reading every review with GulfMix's trained model."),
    },
    {
      name: "Review topics", kind: "TF-IDF on character n-grams + logistic regression",
      job: "Says what each review is about: food, delivery, price, staff, service, app, network, cleanliness or waiting time.",
      checked: "GulfMix_Topics.ipynb: 5-fold cross-validation, a held-out test set, and human-written reviews compared with keyword rules.",
      here: status(true, tm ? `Sorting reviews into topics (${Math.round(Number(tm.human_accuracy) * 100)}% right on real reviews).`
        : `Sorting reviews into topics with GulfMix's topic word list${health?.ai_enabled ? " and the AI" : ""}.`),
    },
    {
      name: "Sales forecast", kind: "LightGBM quantile regression around a year-on-year trend",
      job: "Predicts the next two years, week by week, with a likely range. Knows Ramadan, Eid, UAE holidays, paydays and weekends.",
      checked: "GulfMix_Sales_ML.ipynb: rolling backtests on a real retailer and the Dubai sample, against seasonal-naive and year-on-year baselines.",
      here: !sales?.has_sales ? status(false, "Upload your sales to see a forecast.") : fc?.ml?.used
        ? status(true, `Forecasting your sales: about ${fc.ml.accuracy?.ml_error}% off a week when tested on your recent weeks.`)
        : status(true, fc?.available ? "Forecasting from your sales trend (the learning model joins once it beats it on your data)." : "Needs a few more weeks of sales."),
    },
    {
      name: "Growth pace", kind: "Robust trend (Theil-Sen on log sales), damped; year-on-year once there's a year",
      job: "Answers \"if sales keep going like this, where do we get to?\" from as little as 3 weeks of sales.",
      checked: "Backtested on real sales against \"the last 4 weeks, unchanged\" for the next 3 months.",
      here: sales?.pace?.available ? status(true, `Your sales are ${sales.pace.growth_per_month >= 0 ? "growing" : "shrinking"} about ${Math.abs(sales.pace.growth_per_month)}% a month.`) : status(false, "Needs 3 weeks of sales."),
    },
    {
      name: "What complaints cost", kind: "Regression with branch, weekday, season and holiday controls; block bootstrap",
      job: "Estimates how much sales move when complaints about one topic rise, and what fixing them could be worth.",
      checked: "Tested on 20 simulated cafés with known effects: how often real effects are found, and how often no-effect topics are wrongly flagged.",
      here: cc?.available ? (cc.measurable === false
        ? status(false, "Needs more reviews (about 5 a day) before it can put a reliable price on complaints.")
        : status(true, cc.effects.some((e) => e.clear) ? `${cc.effects.filter((e) => e.clear).map((e) => e.label).join(", ")} complaints clearly cost you sales.` : "No complaint topic clearly costs you sales right now.")) : status(false, "Needs sales and dated reviews."),
    },
    {
      name: "Unusual days", kind: "Out-of-fold LightGBM + robust z-scores (anomaly detection)",
      job: "Flags days when sales were far from what the calendar and history predicted, and lists what else happened.",
      checked: "Fake spikes and drops planted in real sales data: share found, and false alarms per year.",
      here: un?.available ? status(true, `Watching every day: ${un.unusual_total} unusual day${un.unusual_total === 1 ? "" : "s"} found.`) : status(false, "Needs about 4 months of daily sales."),
    },
    ...(company?.bookings ? [{
      name: "No-show risk", kind: "LightGBM classifier with SHAP explanations",
      job: "Gives each upcoming appointment a chance of not turning up, and the two biggest reasons.",
      checked: "GulfMix_NoShow.ipynb: time split on 110,000 real medical appointments and a simulated salon; ROC AUC, calibration, lift.",
      here: ns?.available ? status(true, `Flags the riskiest bookings: they miss ${ns.metrics.lift_top10}× as often as the average client.`) : status(false, "Needs your past appointments."),
    }] : []),
  ];

  return (
    <div className="max-w-4xl">
      <h1 className="text-[40px] font-semibold leading-[1.02] sm:text-[52px]">How GulfMix's models work</h1>
      <p className="mt-3 max-w-[65ch] text-[17px] text-ink-soft">
        What each part of GulfMix does for you. Every one is tested on data it hasn't seen, and only used when it does better than a simple rule.
      </p>
      <ul className="mt-10 space-y-4">
        {models.map((m) => (
          <li key={m.name} className="rounded-2xl border border-line bg-card px-6 py-5">
            <h2 className="text-[20px] font-semibold">{m.name}</h2>
            <p className="mt-1 text-[15px] text-ink-soft">{m.job}</p>
            <p className={`mt-3 flex items-start gap-2 text-[15px] ${m.here.ok ? "text-sea" : "text-ink-soft"}`}>
              <i className={`mt-2 h-2 w-2 shrink-0 rounded-full ${m.here.ok ? "bg-sea" : "bg-line"}`} aria-hidden />
              <span><span className="sr-only">{m.here.ok ? "Working: " : "Not active yet: "}</span>{m.here.text}</span>
            </p>
            <details className="mt-2 text-[13.5px] text-ink-soft">
              <summary className="cursor-pointer underline underline-offset-4 hover:text-ink">How it works</summary>
              <p className="mt-2">{m.kind}. Checked: {m.checked}</p>
            </details>
          </li>
        ))}
      </ul>

      {isAdmin && <section aria-labelledby="real-accuracy" className="mt-12">
        <h2 id="real-accuracy" className="text-[26px] font-semibold">Sentiment accuracy on your real reviews</h2>
        <p className="mt-2 max-w-[70ch] text-[15px] text-ink-soft">
          Staff only. Reviews you checked (Account &gt; Label reviews, or "Right?" on the Reviews page) measure the model on real customers.
          The target is {Math.round((checked?.target || 0.7) * 100)}% right.
        </p>
        {!checked ? <p className="mt-4 text-[15px] text-ink-soft">Sign in and set up your company to use this.</p>
          : !checked.checked ? <p className="mt-4 rounded-xl border border-line bg-card p-4 text-[15px]">No reviews checked yet. Check about 50 on the Reviews page (it takes a few minutes) and the real accuracy shows here.</p>
          : (
          <div className="mt-5 rounded-2xl border border-line bg-card p-6">
            <dl className="grid gap-6 sm:grid-cols-3">
              <div>
                <dt className="text-[14px] text-ink-soft">Right now ({checked.model_now.name === "demo-keywords" ? "keyword rules" : "trained model"})</dt>
                <dd className={`mt-1 font-display text-[40px] font-semibold leading-none ${checked.model_now.accuracy >= checked.target ? "text-sea" : "text-crimson"}`}>
                  {Math.round(checked.model_now.accuracy * 100)}%
                </dd>
                <dd className="mt-1 text-[13px] text-ink-soft">
                  {checked.enough ? `likely between ${Math.round(checked.model_now.low * 100)}% and ${Math.round(checked.model_now.high * 100)}%`
                    : `from only ${checked.checked} review${checked.checked === 1 ? "" : "s"}: check at least 50 for a number you can trust`}
                </dd>
              </div>
              <div>
                <dt className="text-[14px] text-ink-soft">Keyword rules, same reviews</dt>
                <dd className="mt-1 font-display text-[40px] font-semibold leading-none">{Math.round(checked.keyword_rules.accuracy * 100)}%</dd>
              </div>
              <div>
                <dt className="text-[14px] text-ink-soft">Reviews checked</dt>
                <dd className="mt-1 font-display text-[40px] font-semibold leading-none">{checked.checked}</dd>
                <dd className="mt-1 text-[13px] text-ink-soft">{checked.corrected} corrected</dd>
              </div>
            </dl>
            <p className="mt-5 text-[15px]">
              {!checked.enough ? "Keep checking: with fewer than 50 reviews, a few answers move the number a lot."
                : checked.meets_target ? `Meets the ${Math.round(checked.target * 100)}% target on your real reviews.`
                : `Below the ${Math.round(checked.target * 100)}% target on your real reviews. The checked reviews are what fixes it: download them and run GulfMix_Distill.ipynb, which trains on them and only ships a model that does better on checked reviews it didn't train on.`}
            </p>
            {Object.keys(checked.by_style || {}).length > 0 && (
              <p className="mt-2 text-[14px] text-ink-soft">By writing style: {Object.entries(checked.by_style).map(([k, v]) => `${k} ${Math.round(v.accuracy * 100)}% (${v.checked})`).join(", ")}</p>
            )}
            <button onClick={() => { setDlError(""); api.downloadChecked().catch((e) => setDlError(e.message)); }}
              className="mt-4 text-[14px] underline underline-offset-4 hover:text-ink">Download checked reviews (CSV, for training)</button>
            {dlError && <p className="mt-1 text-[13px] text-crimson">{dlError}</p>}
          </div>
        )}
      </section>}
    </div>
  );
}
