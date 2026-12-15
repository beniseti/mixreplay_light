// Mixlight — utilidades comunes de las páginas (API relativa, token del PC, idioma, avisos).
//
// Las páginas viven en <base>/escenario/, <base>/tiras/…: la API está en ../api/ y los estáticos en
// ../static/ (CLAUDE.md, sección 19). En el PC la app abre la página con ?t=<token>; se guarda en
// sessionStorage y se envía en X-Mixlight-Token en cada PUT/POST.

import { setLang, t, applyI18n } from "./i18n.js";

const TOKEN_KEY = "mixlight-token";
function token() {
  const q = new URLSearchParams(location.search).get("t");
  try {
    if (q) sessionStorage.setItem(TOKEN_KEY, q);
    return q || sessionStorage.getItem(TOKEN_KEY) || "";
  } catch (_) { return q || ""; }
}

export async function api(path, { method = "GET", body, query } = {}) {
  const url = new URL("../api/" + path, location.href);
  Object.entries(query || {}).forEach(([k, v]) => url.searchParams.set(k, v));
  const headers = { "Accept": "application/json", "X-Requested-With": "rkbx" };   // lo exige la nube en los PUT/POST con cookie
  const tk = token();
  if (tk) headers["X-Mixlight-Token"] = tk;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const r = await fetch(url, { method, headers, body: body === undefined ? undefined : JSON.stringify(body),
                               credentials: "same-origin" });
  let data = null;
  try { data = await r.json(); } catch (_) { data = null; }
  if (!r.ok) {
    const err = new Error((data && (data.error || data.detail)) || `HTTP ${r.status}`);
    err.status = r.status;
    throw err;
  }
  // la nube responde {layout, saved}; el PC, el montaje directamente
  if (path === "layout" && method === "GET" && data && data.layout) return data.layout;
  return data;
}

// Lee api/info, fija el idioma y traduce la página. Devuelve la info (mode: "local" | "cloud").
export async function boot() {
  let info = { mode: "cloud", can_send: false, lang: document.documentElement.lang || "es" };
  try { info = { ...info, ...(await api("info")) }; } catch (_) { /* sin servidor: solo diseñar */ }
  const lang = new URLSearchParams(location.search).get("lang") || info.lang || "es";
  setLang(lang);
  document.documentElement.lang = lang === "en" ? "en" : "es";
  document.body.classList.toggle("is-local", info.mode === "local");
  document.body.classList.toggle("is-cloud", info.mode !== "local");
  applyI18n(document);
  // enlaces entre páginas conservando el token y el idioma
  document.querySelectorAll("a[data-page]").forEach(a => {
    const u = new URL(`../${a.dataset.page}/`, location.href);
    const tk = token();
    if (tk) u.searchParams.set("t", tk);
    a.href = u.pathname + u.search;
  });
  return info;
}

let toastTimer = 0;
export function toast(msg, kind = "") {
  let el = document.getElementById("ml-toast");
  if (!el) {
    el = document.createElement("div");
    el.id = "ml-toast";
    el.setAttribute("role", "status");
    document.body.appendChild(el);
  }
  el.textContent = msg;
  el.className = "show " + kind;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.className = ""; }, kind === "bad" ? 6000 : 3200);
}

export { t };
