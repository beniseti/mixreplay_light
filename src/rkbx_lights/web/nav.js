// Mixlight — menú común de todas las páginas de luces del navegador (pedido del usuario: «todas las
// opciones deben ser accesibles desde la misma página»). Se incluye con
// <script type="module" src="../static/nav.js"></script>; rellena el `.ml-nav` de la página o, si no
// hay, lo pone en su <header>. Conserva el token del PC (?t=) y el idioma (?lang=). «Mis tiras»,
// «Efectos» y el simulador solo salen en el PC: en la web se prueba (y el escenario se puede guardar y compartir).
// «Con tu sesión» (subir una grabación y verla con luces) solo está en la web.

const PAGES = [
  ["escenario", "Escenario", "Stage"],
  ["tiras", "Mis tiras", "My strips", "local"],
  ["efectos", "Efectos", "Effects", "local"],
  ["vista-previa", "Vista previa", "Preview"],
  ["prueba", "Con tu sesión", "With your set", "cloud"],
  ["simulador", "Simulador", "Simulator", "local"],
];

function param(name, key) {
  const q = new URLSearchParams(location.search).get(name);
  try {
    if (q && key) sessionStorage.setItem(key, q);
    return q || (key ? sessionStorage.getItem(key) : "") || "";
  } catch (_) { return q || ""; }
}

async function mount() {
  const here = location.pathname.replace(/\/+$/, "").split("/").pop();
  const tk = param("t", "mixlight-token");
  const lang0 = param("lang") || document.documentElement.lang || "es";
  let local = false;
  try { const r = await fetch("../api/info"); if (r.ok) { const i = await r.json(); local = i.mode === "local"; } } catch (_) {}
  const en = (document.documentElement.lang || lang0).startsWith("en");
  let nav = document.querySelector(".ml-nav");
  if (!nav) {
    const host = document.querySelector("header") || document.body;
    nav = document.createElement("nav");
    nav.className = "ml-nav ml-nav-inline";
    const brand = host.querySelector(".brand");
    if (brand && brand.nextSibling) host.insertBefore(nav, brand.nextSibling); else host.prepend(nav);
    const css = document.createElement("style");
    css.textContent = `.ml-nav-inline{display:flex;gap:4px;margin:0 8px;flex-wrap:wrap}
.ml-nav-inline a{color:var(--ml-muted,#8A8A93);text-decoration:none;padding:5px 10px;border-radius:var(--ml-radius,8px);font-size:14px}
.ml-nav-inline a[aria-current="page"]{color:var(--ml-bg,#0D0D0F);background:var(--ml-amber,#F0632F)}
.ml-nav-inline a:hover:not([aria-current]){color:var(--ml-text,#EDEDEF);background:var(--ml-panel,#141417)}`;
    document.head.appendChild(css);
  }
  nav.textContent = "";
  for (const [page, es, eng, only] of PAGES) {
    if ((only === "local" && !local) || (only === "cloud" && local)) continue;
    const a = document.createElement("a");
    const u = new URL(`../${page}/`, location.href);
    if (tk) u.searchParams.set("t", tk);
    if (param("lang")) u.searchParams.set("lang", param("lang"));
    a.href = u.pathname + u.search;
    a.dataset.page = page;
    a.textContent = en ? eng : es;
    if (page === "simulador") a.target = "_blank";
    if (page === here) a.setAttribute("aria-current", "page");
    nav.appendChild(a);
  }
}

if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", mount); else mount();
