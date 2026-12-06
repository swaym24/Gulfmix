import { useEffect, useState } from "react";
import { api, clearWorkspaceKey, getWorkspaceKey, setWorkspaceKey } from "../lib/api";
import { Button, CopyButton, SentimentBar } from "./ui";

const fmtDate = (iso) =>
  new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });

const small = "!px-3 !py-1 text-[13px]";

/** A quiet "Saved uploads" link that opens the list of saved results and the private code. */
export default function SavedUploads({ refreshKey, openBatch }) {
  const [open, setOpen] = useState(false);
  const [key, setKey] = useState(getWorkspaceKey());
  const [uploads, setUploads] = useState([]);
  const [error, setError] = useState("");
  const [code, setCode] = useState("");
  const [showCode, setShowCode] = useState(false);

  useEffect(() => { setKey(getWorkspaceKey()); }, [refreshKey]);
  useEffect(() => {
    if (!key) { setUploads([]); return; }
    api.history().then((d) => setUploads(d.uploads || [])).catch((e) => setError(e.message));
  }, [key, refreshKey]);

  async function join() {
    setError("");
    const previous = getWorkspaceKey();
    setWorkspaceKey(code.trim());
    try { await api.getWorkspace(); setKey(code.trim()); setCode(""); }
    catch (e) { setWorkspaceKey(previous); setError(e.message); }
  }
  async function openOne(id) {
    try { openBatch(await api.historyItem(id)); setOpen(false); window.scrollTo({ top: 0, behavior: "smooth" }); }
    catch (e) { setError(e.message); }
  }
  async function remove(id) {
    if (!window.confirm("Delete this saved upload and its reviews? This can't be undone.")) return;
    try { await api.deleteHistory(id); setUploads((await api.history()).uploads || []); } catch (e) { setError(e.message); }
  }
  function forget() {
    if (!window.confirm("Remove your saved uploads from this browser? They stay saved, and your code opens them again.")) return;
    clearWorkspaceKey(); setKey(""); setUploads([]);
  }

  return (
    <div className={open ? "order-last w-full" : ""}>
      <button
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        className="text-[14px] text-ink-soft underline decoration-line underline-offset-4 hover:text-ink"
      >
        {open ? "Hide saved uploads" : `Saved uploads${uploads.length ? ` (${uploads.length})` : ""}`}
      </button>

      {open && (
        <div className="mt-3 rounded-2xl border border-line bg-card px-6 py-5">
          {uploads.length ? (
            <ul className="divide-y divide-line">
              {uploads.map((u) => (
                <li key={u.id} className="grid items-center gap-3 py-3 sm:grid-cols-[minmax(0,1fr)_180px_auto]">
                  <div className="min-w-0">
                    <p className="truncate text-[15px] font-medium">{u.label || "Reviews"}</p>
                    <p className="text-[13px] text-ink-soft">{fmtDate(u.created_at)}, {u.total} reviews</p>
                  </div>
                  <SentimentBar values={u} />
                  <div className="flex gap-2">
                    <Button variant="quiet" className={small} onClick={() => openOne(u.id)}>Open</Button>
                    <Button variant="quiet" className={small} onClick={() => remove(u.id)}>Delete</Button>
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-[15px] text-ink-soft">Nothing saved yet. Results you analyse with "Save my results" ticked appear here.</p>
          )}

          <div className="mt-4 border-t border-line pt-4 text-[14px] text-ink-soft">
            {key ? (
              <div className="flex flex-wrap items-center gap-2">
                <span>Private code, to open these on another device:</span>
                <code className="rounded-lg bg-tide px-2.5 py-1 text-[13px] text-ink">{showCode ? key : "••••••••••••"}</code>
                <Button variant="quiet" className={small} onClick={() => setShowCode(!showCode)}>{showCode ? "Hide" : "Show"}</Button>
                <CopyButton text={key} />
                <Button variant="quiet" className={small} onClick={forget}>Remove from this browser</Button>
              </div>
            ) : (
              <div className="flex flex-wrap items-center gap-2">
                <span>Saved on another device? Paste your code:</span>
                <input value={code} onChange={(e) => setCode(e.target.value)} aria-label="Your private code"
                  className="w-56 rounded-full border border-line bg-paper px-3 py-1 text-ink focus:border-ink focus:outline-none" />
                <Button variant="quiet" className={small} onClick={join} disabled={!code.trim()}>Open</Button>
              </div>
            )}
            {error && <p className="mt-2 text-crimson">{error}</p>}
          </div>
        </div>
      )}
    </div>
  );
}
