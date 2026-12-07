const signed = (v) => (v == null ? "new" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v)}%`);

/** Sales by product: best sellers, what's rising or falling, and the few products that make most of the money. */
export default function Products({ p, money }) {
  if (!p?.has_products) {
    return (
      <section aria-labelledby="products-title" className="mt-12">
        <h2 id="products-title" className="text-[26px] font-semibold">Products</h2>
        <p className="mt-2 max-w-[70ch] text-[15px] text-ink-soft">
          Upload a sales file with an item or product column (most POS "sales by item" exports have one) and GulfMix shows your best sellers,
          what's rising or falling, and which few products make most of your sales.
        </p>
      </section>
    );
  }
  return (
    <section aria-labelledby="products-title" className="mt-12">
      <h2 id="products-title" className="text-[26px] font-semibold">Products</h2>
      <p className="mt-2 text-[15px] text-ink-soft">Last {p.weeks} weeks compared with the {p.weeks} weeks before. {p.pareto}.</p>
      <div className="mt-5 grid gap-8 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <table className="w-full text-left text-[15px]">
          <thead className="text-[13px] text-ink-soft">
            <tr className="border-b border-line">
              <th className="py-2 pr-3 font-normal">Product</th><th className="py-2 pr-3 font-normal">Sales</th>
              <th className="py-2 pr-3 font-normal">Share</th><th className="py-2 font-normal">Change</th>
            </tr>
          </thead>
          <tbody>
            {p.top.map((x) => (
              <tr key={x.product} className="border-b border-line">
                <td className="py-2 pr-3">{x.product}{x.group === "A" && <span className="ml-2 rounded-full bg-sea/15 px-2 py-0.5 text-[12px] text-sea">top 80%</span>}</td>
                <td className="py-2 pr-3">{money(x.amount)}{x.quantity ? <span className="block text-[12px] text-ink-soft">{Math.round(x.quantity).toLocaleString()} sold</span> : null}</td>
                <td className="py-2 pr-3">{x.share}%</td>
                <td className={`py-2 ${x.change > 10 ? "text-sea" : x.change < -10 ? "text-crimson" : ""}`}>{signed(x.change)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="space-y-6 text-[15px]">
          {[["Rising", p.rising, "text-sea"], ["Falling", p.falling, "text-crimson"]].map(([title, list, cls]) => (
            <div key={title}>
              <h3 className="text-[18px] font-semibold">{title}</h3>
              {list.length ? (
                <ul className="mt-2 space-y-1">{list.map((x) => <li key={x.product}>{x.product} <span className={cls}>{signed(x.change)}</span></li>)}</ul>
              ) : <p className="mt-1 text-ink-soft">Nothing moved more than 10%.</p>}
            </div>
          ))}
          {p.stopped?.length > 0 && <p className="text-ink-soft">No sales lately: {p.stopped.join(", ")}.</p>}
        </div>
      </div>
    </section>
  );
}
