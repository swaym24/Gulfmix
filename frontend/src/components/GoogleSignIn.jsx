import { useEffect, useRef, useState } from "react";

const CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID || "";
let scriptPromise = null;

function loadScript() {
  if (window.google?.accounts?.id) return Promise.resolve();
  if (!scriptPromise) {
    scriptPromise = new Promise((resolve, reject) => {
      const s = Object.assign(document.createElement("script"), { src: "https://accounts.google.com/gsi/client", async: true, defer: true });
      s.onload = resolve;
      s.onerror = () => { scriptPromise = null; reject(new Error("Couldn't load Google sign-in. Check your connection.")); };
      document.head.appendChild(s);
    });
  }
  return scriptPromise;
}

/** Google's own "Continue with Google" button. Calls onCredential with the ID token Google returns. */
export default function GoogleSignIn({ onCredential, theme = "dark" }) {
  const box = useRef(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!CLIENT_ID) return;
    let cancelled = false;
    loadScript().then(() => {
      if (cancelled || !box.current) return;
      window.google.accounts.id.initialize({ client_id: CLIENT_ID, callback: (r) => onCredential(r.credential) });
      box.current.innerHTML = "";
      window.google.accounts.id.renderButton(box.current, {
        theme: theme === "dark" ? "filled_black" : "outline", size: "large", shape: "pill", text: "continue_with",
      });
    }).catch((e) => setError(e.message));
    return () => { cancelled = true; };
  }, [theme]);   // eslint-disable-line react-hooks/exhaustive-deps

  if (!CLIENT_ID) {
    return (
      <p className="max-w-[60ch] text-[14px] text-ink-soft">
        Sign in with Google isn't switched on yet. Add <code className="rounded bg-tide px-1">VITE_GOOGLE_CLIENT_ID</code> to the
        website settings and <code className="rounded bg-tide px-1">GOOGLE_CLIENT_ID</code> to the backend.
      </p>
    );
  }
  return (
    <div>
      <div ref={box} className="min-h-[44px]" />
      {error && <p className="mt-2 text-[14px] text-crimson">{error}</p>}
    </div>
  );
}
