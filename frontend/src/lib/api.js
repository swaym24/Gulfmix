// Backend address. Locally: http://localhost:8000. In production set VITE_API_URL in Vercel.
const RAW_API = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/$/, "");
export const API_URL = /^https?:\/\//.test(RAW_API) ? RAW_API : `https://${RAW_API}`; // Render gives the host only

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

// Private workspace code: lets a business see its saved reviews. Kept only in this browser.
const WS = "gulfmix.workspace";
export function getWorkspaceKey() { return loadPref(WS); }
export function setWorkspaceKey(key) { savePref(WS, key); }
export function clearWorkspaceKey() { try { localStorage.removeItem(WS); } catch { /* ignore */ } }
const keyHeader = (use = true) => (use && getWorkspaceKey() ? { "X-Workspace-Key": getWorkspaceKey() } : {});

const json = (body, method = "POST", useKey = true) => ({
  method,
  headers: { "Content-Type": "application/json", ...keyHeader(useKey) },
  body: JSON.stringify(body),
});

// Creates this browser's private workspace the first time something is saved
export async function ensureWorkspace(business = "") {
  if (getWorkspaceKey()) return getWorkspaceKey();
  const ws = await api.createWorkspace(business);
  setWorkspaceKey(ws.key);
  return ws.key;
}

export const api = {
  health: () => request("/health"),
  places: (q) => request(`/places?q=${encodeURIComponent(q)}`),
  analyze: (text) => request("/analyze", json({ text })),
  // save = true sends the workspace code, so the results are stored in history
  // owner = "" for my business, or a competitor's name
  analyzeBatch: (texts, label = "", save = false, owner = "") => request("/analyze-batch", json({ texts, label, owner }, "POST", save)),
  analyzeCsv: (file, save = false, owner = "") => {
    const form = new FormData();
    form.append("file", file);
    form.append("owner", owner);
    return request("/analyze-csv", { method: "POST", body: form, headers: keyHeader(save) });
  },
  createWorkspace: (business) => request("/workspaces", json({ business })),
  getWorkspace: () => request("/workspace", { headers: keyHeader() }),
  renameWorkspace: (business) => request("/workspace", json({ business }, "PATCH")),
  history: () => request("/history", { headers: keyHeader() }),
  historyItem: (id) => request(`/history/${id}`, { headers: keyHeader() }),
  searchHistory: ({ q = "", owner = null, sentiment = null } = {}) => {
    const qs = new URLSearchParams({ q });
    if (owner !== null) qs.set("owner", owner);
    if (sentiment) qs.set("sentiment", sentiment);
    return request(`/history/search?${qs}`, { headers: keyHeader() });
  },
  fetchAndAnalyze: (name, address = "", mine = false, branch = "") => request("/reviews/fetch-and-analyze", json({ name, address, mine, branch })),
  salesDashboard: (currency = "AED") => request(`/sales/dashboard?currency=${currency}`, { headers: keyHeader() }),
  salesUpload: (file, currency = "AED") => {
    const form = new FormData();
    form.append("file", file);
    form.append("currency", currency);
    return request("/sales/upload", { method: "POST", body: form, headers: keyHeader() });
  },
  salesSample: () => request("/sales/sample", { method: "POST", headers: keyHeader() }),
  salesClear: () => request("/sales", { method: "DELETE", headers: keyHeader() }),
  salesExplain: (currency = "AED") => request("/ai/sales-explain", json({ currency })),
  foodicsConnect: () => request("/integrations/foodics/connect", { method: "POST", headers: keyHeader() }),
  foodicsSync: () => request("/integrations/foodics/sync", { method: "POST", headers: keyHeader() }),
  foodicsDisconnect: () => request("/integrations/foodics", { method: "DELETE", headers: keyHeader() }),
  addSearch: (name, address = "") => request("/searches", json({ name, address })),
  deleteSearch: (id) => request(`/searches/${id}`, { method: "DELETE", headers: keyHeader() }),
  deleteHistory: (id) => request(`/history/${id}`, { method: "DELETE", headers: keyHeader() }),
  reply: (payload) => request("/ai/reply", json(payload)),
  summary: (payload) => request("/ai/summary", json(payload)),
  translate: (texts, language = "English") => request("/ai/translate", json({ texts, language })),
};

// Small helpers for remembering the business name (storage can be unavailable)
export function loadPref(key, fallback = "") {
  try { return localStorage.getItem(key) ?? fallback; } catch { return fallback; }
}
export function savePref(key, value) {
  try { localStorage.setItem(key, value); } catch { /* ignore */ }
}
