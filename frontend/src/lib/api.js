// Backend address. Locally: http://localhost:8000. In production set VITE_API_URL in Vercel.
const RAW_API = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/$/, "");
// Render may give only a host, or even just the internal service name ("gulfmix-api"), which browsers can't find:
// turn either into the public https://<name>.onrender.com address
const HOST = /^https?:\/\//.test(RAW_API) ? RAW_API : `https://${RAW_API}`;
export const API_URL = /^https:\/\/[^./:]+$/.test(HOST) ? `${HOST}.onrender.com` : HOST;

async function request(path, options = {}) {
  let res;
  try {
    res = await fetch(`${API_URL}${path}`, options);
  } catch {
    throw new Error((API_URL.includes("localhost") || API_URL.includes("127.0.0.1")
      ? `Can't reach the API at ${API_URL}. Start the backend: in a terminal, cd into backend and run "uvicorn app.main:app --reload", then refresh this page.`
      : "Can't reach the server. The free server sleeps when nobody uses it: wait a minute and try again."));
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
// Signed-in session (Sign in with Google). The session proves who you are; the workspace code says which company.
const SESSION = "gulfmix.session";
export function getSession() { return loadPref(SESSION); }
export function setSession(token) { savePref(SESSION, token); }
export function clearSession() { try { localStorage.removeItem(SESSION); } catch { /* ignore */ } }
const sessionHeader = () => (getSession() ? { Authorization: `Bearer ${getSession()}` } : {});
const keyHeader = (use = true) => ({ ...sessionHeader(), ...(use && getWorkspaceKey() ? { "X-Workspace-Key": getWorkspaceKey() } : {}) });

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

async function download(path, fallbackName) {
  let res;
  try { res = await fetch(`${API_URL}${path}`, { headers: keyHeader() }); }
  catch { throw new Error((API_URL.includes("localhost") || API_URL.includes("127.0.0.1")
    ? `Can't reach the API at ${API_URL}. Start the backend: in a terminal, cd into backend and run "uvicorn app.main:app --reload", then refresh this page.`
    : "Can't reach the server. The free server sleeps when nobody uses it: wait a minute and try again.")); }
  if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || `Download failed (${res.status})`);
  const name = (res.headers.get("content-disposition") || "").match(/filename="(.+)"/)?.[1] || fallbackName;
  const url = URL.createObjectURL(await res.blob());
  Object.assign(document.createElement("a"), { href: url, download: name }).click();
  URL.revokeObjectURL(url);
}

export const api = {
  health: () => request("/health"),
  places: (q, category = "", mode = "smart") =>
    request(`/places?${new URLSearchParams({ q, category, mode })}`),
  analyze: (text) => request("/analyze", json({ text })),
  // save = true sends the workspace code, so the results are stored in history
  // owner = "" for my business, or a competitor's name
  analyzeBatch: (texts, label = "", save = false, owner = "", branch = "") => request("/analyze-batch", json({ texts, label, owner, branch }, "POST", save)),
  analyzeCsv: (file, save = false, owner = "", branch = "") => {
    const form = new FormData();
    form.append("file", file);
    form.append("owner", owner);
    form.append("branch", branch);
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
  // accounts and company
  googleSignIn: (credential) => request("/auth/google", json({ credential })),
  emailStart: (email) => request("/auth/email/start", json({ email }, "POST", false)),
  emailVerify: (email, code) => request("/auth/email/verify", json({ email, code })),
  salesManual: (row) => request("/sales/manual", json(row)),
  me: () => request("/auth/me", { headers: keyHeader() }),
  logout: () => request("/auth/logout", { method: "POST", headers: keyHeader(false) }),
  company: () => request("/company", { headers: keyHeader() }),
  patchCompany: (fields) => request("/company", json(fields, "PATCH")),
  newCompany: () => request("/company/new", { method: "POST", headers: keyHeader(false) }),
  people: () => request("/company/people", { headers: keyHeader() }),
  invite: (email) => request("/company/invites", json({ email })),
  uninvite: (id) => request(`/company/invites/${id}`, { method: "DELETE", headers: keyHeader() }),
  removeMember: (id) => request(`/company/members/${id}`, { method: "DELETE", headers: keyHeader() }),
  // my own reviews
  myReviews: () => request("/my-reviews", { headers: keyHeader() }),
  markReplied: (id, replied = true) => request(`/my-reviews/${id}/replied`, json({ replied })),
  checkReview: (id, sentiment) => request(`/my-reviews/${id}/check`, json({ sentiment })),
  checkedStats: () => request("/my-reviews/checked", { headers: keyHeader() }),
  downloadChecked: () => download("/my-reviews/checked.csv", "checked_reviews.csv"),
  labelQueue: () => request("/admin/label-queue?limit=20", { headers: keyHeader(false) }),
  label: (id, sentiment) => request(`/admin/label/${id}`, json({ sentiment }, "POST", false)),
  downloadAllChecked: () => download("/labels/all.csv", "checked_reviews.csv"),
  // sales
  salesWeekly: (currency = "AED", week = "") => request(`/sales/weekly?${new URLSearchParams({ currency, week })}`, { headers: keyHeader() }),
  weeklyAI: (currency = "AED", week = "") => request("/ai/weekly-sales", json({ currency, week })),
  salesAsk: (question, currency = "AED") => request("/ai/sales-ask", json({ question, currency })),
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
  demo: () => request("/demo", { method: "POST" }),
  linkGoogle: (branch, name, address) => request("/reviews/link", json({ branch, name, address })),
  refreshReviews: () => request("/reviews/refresh", { method: "POST", headers: keyHeader() }),
  testEmail: () => request("/notifications/test", { method: "POST", headers: keyHeader() }),
  exportExcel: (currency = "AED") => download(`/export/sales.xlsx?currency=${currency}`, "GulfMix sales.xlsx"),
  salesML: (currency = "AED") => request(`/sales/ml?currency=${currency}`, { headers: keyHeader() }),
  // appointments
  bookingsDashboard: (currency = "AED") => request(`/bookings/dashboard?currency=${currency}`, { headers: keyHeader() }),
  bookingsUpload: (file) => {
    const form = new FormData();
    form.append("file", file);
    return request("/bookings/upload", { method: "POST", body: form, headers: keyHeader() });
  },
  bookingsDay: (payload) => request("/bookings/day", json(payload)),
  bookingsSample: () => request("/bookings/sample", { method: "POST", headers: keyHeader() }),
  bookingsClear: () => request("/bookings", { method: "DELETE", headers: keyHeader() }),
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
