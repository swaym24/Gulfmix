import { useEffect, useState } from "react";
import { api, getWorkspaceKey } from "../lib/api";

/** Every model GulfMix runs, what it does, how it was checked, and how it's doing on this company's data. */
export default function Models({ health, company }) {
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
    api.checkedStats().then(setChecked).catch(() => setChecked(null));
  }, [company?.bookings]);

  const fc = sales?.forecast, cc = ml?.complaints, un = ml?.unusual, ns = bookings?.model, tm = health?.topic_model;
  const status = (ok, text) => ({ ok, text });
  const models = [
    {
      name: "Sentiment", kind: "Fine-tuned transformer (XLM-RoBERTa), exported to ONNX",
      job: "Reads each review in English, Arabic, Arabizi or a mix and says negative, neutral or positive.",
      checked: "Trained in GulfMix.ipynb on Gulf reviews plus public Arabic, Arabizi and English sets; tested on human-written Gulf reviews it never saw.",
      here: health?.demo_mode ? status(true, "Running GulfMix's Gulf keyword rules. On 52 hand-written Gulf reviews they beat the fine-tuned model (0.69 vs 0.46 macro-F1), so they're used until a trained model beats them on real, checked reviews (see below).")
        : health?.model_info?.gulf_seed_f1 ? status(true, `Distilled version of the transformer (fits a small server): macro-F1 ${health.model_info.gulf_seed_f1} on human-written Gulf reviews, vs ${health.model_info.teacher_gulf_seed_f1} for the full transformer; agrees with it on ${health.model_info.agreement} of unseen reviews.`)
        : status(true, `Running ${health?.model || "the trained model"}.`),
    },
    {
      name: "Review topics", kind: "TF-IDF on character n-grams + logistic regression",
      job: "Says what each review is about: food, delivery, price, staff, service, app, network, cleanliness or waiting time.",
      checked: "GulfMix_Topics.ipynb: 5-fold cross-validation, a held-out test set, and human-written reviews compared with keyword rules.",
      here: tm ? status(true, `Trained on ${tm.trained_on} reviews; ${Math.round(Number(tm.human_accuracy) * 100)}% right on human-written reviews.`)
        : status(false, "Not trained yet: topics come from the AI or keyword rules. Run GulfMix_Topics.ipynb to add it."),
    },
    {
      name: "Sales forecast", kind: "LightGBM quantile regression around a year-on-year trend",
      job: "Predicts the next two years, week by week, with a likely range. Knows Ramadan, Eid, UAE holidays, paydays and weekends.",
      checked: "GulfMix_Sales_ML.ipynb: rolling backtests on a real retailer and the Dubai sample, against seasonal-naive and year-on-year baselines.",
      here: !sales?.has_sales ? status(false, "Needs sales.") : fc?.ml?.used
        ? status(true, `Used: off by ${fc.ml.accuracy?.ml_error}% a week on your last ${fc.ml.accuracy?.weeks_tested} weeks, vs ${fc.ml.accuracy?.simple_error}% for the simple method.`)
        : status(false, fc?.ml?.reason ? `Not used: ${fc.ml.reason}.` : fc?.reason || "Not enough sales yet."),
    },
    {
      name: "Growth pace", kind: "Robust trend (Theil-Sen on log sales), damped; year-on-year once there's a year",
      job: "Answers \"if sales keep going like this, where do we get to?\" from as little as 3 weeks of sales.",
      checked: "Backtested on real sales against \"the last 4 weeks, unchanged\" for the next 3 months.",
      here: sales?.pace?.available ? status(true, `${sales.pace.growth_per_month >= 0 ? "+" : ""}${sales.pace.growth_per_month}% a month, from ${sales.pace.basis}.`) : status(false, sales?.pace?.reason || "Needs sales."),
    },
    {
      name: "What complaints cost", kind: "Regression with branch, weekday, season and holiday controls; block bootstrap",
      job: "Estimates how much sales move when complaints about one topic rise, and what fixing them could be worth.",
      checked: "Tested on 20 simulated cafés with known effects: how often real effects are found, and how often no-effect topics are wrongly flagged.",
      here: cc?.available ? (cc.measurable === false
        ? status(false, `Not measurable yet: about ${cc.reviews_per_day} reviews a day is too few to separate a real effect from chance.`)
        : status(true, `${cc.effects.filter((e) => e.clear).length} topic(s) with a clear cost, from ${cc.days} days and ${cc.negative_reviews} complaints.`)) : status(false, cc?.reason || "Needs sales and dated reviews."),
    },
    {
      name: "Unusual days", kind: "Out-of-fold LightGBM + robust z-scores (anomaly detection)",
      job: "Flags days when sales were far from what the calendar and history predicted, and lists what else happened.",
      checked: "Fake spikes and drops planted in real sales data: share found, and false alarms per year.",
      here: un?.available ? status(true, `A normal day is within about ${un.typical_error}%; ${un.unusual_total} unusual day(s) found.`) : status(false, un?.reason || "Needs sales."),
    },
    ...(company?.bookings ? [{
      name: "No-show risk", kind: "LightGBM classifier with SHAP explanations",
      job: "Gives each upcoming appointment a chance of not turning up, and the two biggest reasons.",
      checked: "GulfMix_NoShow.ipynb: time split on 110,000 real medical appointments and a simulated salon; ROC AUC, calibration, lift.",
      here: ns?.available ? status(true, `AUC ${ns.metrics.auc} on your newest ${ns.metrics.tested} appointments; riskiest 10% miss ${ns.metrics.lift_top10}× as often.`) : status(false, ns?.reason || "Needs appointments."),
    }] : []),
  ];

  return (
    <div className="max-w-4xl">
      <h1 className="text-[40px] font-semibold leading-[1.02] sm:text-[52px]">How GulfMix's models work</h1>
      <p className="mt-3 max-w-[65ch] text-[17px] text-ink-soft">
        Every number in GulfMix comes from one of these models. Each is trained on your own data where it can be, tested on data it hasn't seen, and only used when it beats a simple rule.
      </p>
      <ul className="mt-10 space-y-4">
        {models.map((m) => (
          <li key={m.name} className="rounded-2xl border border-line bg-card px-6 py-5">
            <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
              <h2 className="text-[20px] font-semibold">{m.name}</h2>
              <span className="text-[13px] text-ink-soft">{m.kind}</span>
            </div>
            <p className="mt-2 text-[15px]">{m.job}</p>
            <p className="mt-1 text-[14px] text-ink-soft">How it's checked: {m.checked}</p>
            <p className={`mt-3 flex items-start gap-2 text-[14px] ${m.here.ok ? "text-sea" : "text-ink-soft"}`}>
              <i className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${m.here.ok ? "bg-sea" : "bg-line"}`} aria-hidden />
              <span><span className="sr-only">{m.here.ok ? "Working: " : "Not active: "}</span>For {company?.name || "you"}: {m.here.text}</span>
            </p>
          </li>
        ))}
      </ul>

      <section aria-labelledby="real-accuracy" className="mt-12">
        <h2 id="real-accuracy" className="text-[26px] font-semibold">Sentiment accuracy on your real reviews</h2>
        <p className="mt-2 max-w-[70ch] text-[15px] text-ink-soft">
          Test sets only go so far. On the Reviews page, each review asks "Right?": answer Yes, or pick what it really is.
          Corrections fix that review everywhere, and every answer measures the model on real customers.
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
      </section>
    </div>
  );
}
