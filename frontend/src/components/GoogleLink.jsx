import { useState } from "react";
import { api, ensureWorkspace } from "../lib/api";
import { Button } from "./ui";

/** Links each branch to its Google listing. Reviews come in now, and the newest ones are added every week. */
export default function GoogleLink({ company, autoReviews, onLinked }) {
  const branches = company?.branches?.length ? company.branches : [{ name: company?.name || "Main", area: "" }];
  const [names, setNames] = useState(() => Object.fromEntries(branches.map((b) => [b.name, b.place?.name || `${company?.name || ""} ${b.area || b.name}`.trim()])));
  const [state, setState] = useState({});

  if (!autoReviews) {
    return <p className="text-[14px] text-ink-soft">Automatic Google reviews need the review service (SERPAPI_KEY) switched on in the backend. Until then, upload or paste reviews.</p>;
  }
  async function link(b) {
    setState((s) => ({ ...s, [b.name]: { busy: true } }));
    try {
      await ensureWorkspace();
      const r = await api.linkGoogle(b.name, names[b.name], b.area || "");
      setState((s) => ({ ...s, [b.name]: { ok: `Linked to ${r.place.name}${r.place.address ? `, ${r.place.address}` : ""}. ${r.new} reviews added.` } }));
      onLinked?.();
    } catch (e) { setState((s) => ({ ...s, [b.name]: { error: e.message } })); }
  }
  return (
    <ul className="space-y-3">
      {branches.map((b) => {
        const st = state[b.name] || {};
        return (
          <li key={b.name} className="rounded-xl border border-line p-4">
            <div className="flex flex-wrap items-end gap-3">
              <label className="min-w-[240px] flex-1 text-[14px]">
                <span className="font-medium">{b.name}</span>{b.place && !st.ok ? <span className="text-sea">, linked</span> : null}
                <input value={names[b.name] || ""} onChange={(e) => setNames({ ...names, [b.name]: e.target.value })}
                  aria-label={`Google Maps name for ${b.name}`} placeholder="Name as it appears on Google Maps"
                  className="mt-1 w-full rounded-lg border border-line bg-paper px-3 py-2 text-[15px] focus:border-ink focus:outline-none" />
              </label>
              <Button variant="quiet" className="!px-4 !py-2 text-[14px]" disabled={st.busy || !names[b.name]?.trim()} onClick={() => link(b)}>
                {st.busy ? "Finding…" : b.place ? "Link again" : "Find on Google"}
              </Button>
            </div>
            {st.ok && <p className="mt-2 text-[14px] text-sea">{st.ok}</p>}
            {st.error && <p role="alert" className="mt-2 text-[14px] text-crimson">{st.error}</p>}
          </li>
        );
      })}
    </ul>
  );
}
