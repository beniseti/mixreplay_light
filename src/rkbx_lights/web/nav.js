// Mixlight — menú común de todas las páginas de luces del navegador (pedido del usuario: «todas las
// opciones deben ser accesibles desde la misma página»). Se incluye con
// <script type="module" src="../static/nav.js"></script>; rellena el `.ml-nav` de la página o, si no
// hay, lo pone en su <header>. Conserva el token del PC (?t=) y el idioma (?lang=). «Mis tiras»,
// «Efectos» y el simulador solo salen en el PC. En la web la cabecera (logo, menú, idioma y cuenta) la pone
// el servidor (rkbx_cloud/mixlight.py, top_bar) y aquí no se hace nada.

const PAGES = [
  ["vista-previa", "Vista previa", "Preview"],
  ["escenario", "Configurador", "Configurator"],
  ["tiras", "Mis tiras", "My strips"],
  ["efectos", "Efectos", "Effects"],
  ["simulador", "Simulador", "Simulator"],
];

function param(name, key) {
  const q = new URLSearchParams(location.search).get(name);
  try {
    if (q && key) sessionStorage.setItem(key, q);
    return q || (key ? sessionStorage.getItem(key) : "") || "";
  } catch (_) { return q || ""; }
}

function mount() {
  if (document.querySelector(".ml-bar")) return;
  const here = location.pathname.replace(/\/+$/, "").split("/").pop();
  const tk = param("t", "mixlight-token");
  const lang0 = param("lang") || document.documentElement.lang || "es";
  const own = document.querySelector(".ml-brand, header:not(dialog header) .brand");      // el nombre de la página → logo con enlace
  if (own) {
    const logo = document.createElement("a");
    logo.className = "ml-logo brand";
    logo.href = "../" + (tk ? `?t=${encodeURIComponent(tk)}` : "");
    logo.innerHTML = '<span class="mark" aria-hidden="true"></span>Mixlight';
    own.replaceWith(logo);
  }
  if (!document.querySelector('link[rel~="icon"]')) {          // en la web lo pone el servidor
    const icon = document.createElement("link");
    icon.rel = "icon"; icon.type = "image/svg+xml"; icon.href = "../static/mixlight-icon.svg";
    document.head.append(icon);
  }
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
.ml-nav-inline a[aria-current="page"]{color:var(--ml-text,#EDEDEF);background:var(--ml-line,#26262B)}
.ml-nav-inline a:hover:not([aria-current]){color:var(--ml-text,#EDEDEF);background:var(--ml-panel,#141417)}`;
    document.head.appendChild(css);
  }
  nav.textContent = "";
  for (const [page, es, eng] of PAGES) {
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
