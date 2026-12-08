import { useState } from "react";
import Sales from "./Sales";
import History from "./History";
import Models from "./Models";

/** Your sales, competitors, and how GulfMix's models work, in one place. */
export default function Insights({ view, setView, ...props }) {
  const [own, setOwn] = useState(view || "sales");
  const pick = (v) => { setOwn(v); setView?.(v); };
  return (
    <div>
      <div role="tablist" aria-label="Insights" className="mb-10 flex w-fit rounded-full border border-line p-0.5">
        {[["sales", "Your sales"], ["competitors", "Competitors"], ["models", "Models"]].map(([id, label]) => (
          <button key={id} role="tab" aria-selected={own === id} onClick={() => pick(id)}
            className={`rounded-full px-4 py-1.5 text-[15px] ${own === id ? "bg-ink text-paper" : "text-ink-soft hover:text-ink"}`}>{label}</button>
        ))}
      </div>
      {own === "models" ? <Models health={props.health} company={props.company} isAdmin={props.isAdmin} /> : own === "sales"
        ? <Sales dbAvailable={props.dbAvailable} company={props.company} business={props.business} autoReviews={props.autoReviews}
            aiEnabled={props.aiEnabled} foodicsNotice={props.foodicsNotice} />
        : <History dbAvailable={props.dbAvailable} autoReviews={props.autoReviews} openBusiness={props.openBusiness} business={props.business}
            aiEnabled={props.aiEnabled} onCompanyChange={props.onCompanyChange} />}
    </div>
  );
}
