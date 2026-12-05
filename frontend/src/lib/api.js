// Backend address. Locally: http://localhost:8000. In production set VITE_API_URL in Vercel.
export const API_URL = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/$/, "");

async function request(path, options = {}) {
  let res;
  try {
    res = await fetch(`${API_URL}${path}`, options);
  } catch {
    throw new Error(`Can't reach the API at ${API_URL}. Is the backend running?`);
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `Request failed (${res.status})`);
  return data;
}

const json = (body) => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const api = {
  health: () => request("/health"),
  analyze: (text) => request("/analyze", json({ text })),
  analyzeBatch: (texts) => request("/analyze-batch", json({ texts })),
  analyzeCsv: (file) => {
    const form = new FormData();
    form.append("file", file);
    return request("/analyze-csv", { method: "POST", body: form });
  },
  reply: (payload) => request("/ai/reply", json(payload)),
  summary: (payload) => request("/ai/summary", json(payload)),
};

// Small helpers for remembering the business name (storage can be unavailable)
export function loadPref(key, fallback = "") {
  try { return localStorage.getItem(key) ?? fallback; } catch { return fallback; }
}
export function savePref(key, value) {
  try { localStorage.setItem(key, value); } catch { /* ignore */ }
}
