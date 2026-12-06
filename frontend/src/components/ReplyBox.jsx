import { useState } from "react";
import { api } from "../lib/api";
import { Button, CopyButton } from "./ui";

/** Asks the AI for a suggested public reply to one review. */
export default function ReplyBox({ review, business, compact = false }) {
  const [reply, setReply] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function write() {
    setBusy(true); setError("");
    try {
      const r = await api.reply({ text: review.text, sentiment: review.sentiment, business });
      setReply(r.reply);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  if (!reply) {
    return (
      <div>
        <Button variant="quiet" onClick={write} disabled={busy} className={compact ? "!px-3 !py-1.5 text-[13px]" : ""}>
          {busy ? "Writing a reply…" : "Suggest a reply"}
        </Button>
        {error && <p className="mt-2 text-[13px] text-crimson">{error}</p>}
      </div>
    );
  }
  return (
    <div className="rounded-xl border border-sea/40 bg-sea/5 p-4">
      <p dir="auto" className="text-[15px] leading-relaxed">{reply}</p>
      <div className="mt-3 flex gap-2">
        <CopyButton text={reply} />
        <Button variant="quiet" className="!px-3 !py-1.5 text-[13px]" onClick={write} disabled={busy}>
          {busy ? "Rewriting…" : "Write another"}
        </Button>
      </div>
    </div>
  );
}
