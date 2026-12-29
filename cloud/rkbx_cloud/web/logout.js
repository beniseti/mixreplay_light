// Botón «Cerrar sesión» en la cabecera de todas las páginas de la web, solo con la sesión iniciada.
// Lo añade el servidor (i18n.LOGOUT); las páginas del PC no lo llevan.
"use strict";
(async function () {
  const head = ["#logoutSlot", "header .right", "header .row", "header .wrap", "header", ".ml-top"]
    .map((q) => [...document.querySelectorAll(q)].find((e) => !e.closest("dialog"))).find(Boolean);
  if (!head || /\/(entrar|login)$/.test(location.pathname)) return;
  let s = null;
  try { s = await (await fetch("/api/v1/session", {credentials: "same-origin"})).json(); } catch (e) { return; }
  if (!s.logged_in) return;
  const en = document.documentElement.lang === "en";
  const acc = document.getElementById("navAccount"), adm = document.getElementById("navAdmin");     // cabecera de Mixlight
  if (acc) {
    acc.textContent = s.is_admin ? (en ? "Administration" : "Administración") : (en ? "My account" : "Mi cuenta");
    acc.href = (en ? "/en" : "") + (s.is_admin ? "/admin" : en ? "/account" : "/cuenta");
  }
  if (adm) adm.hidden = !s.is_admin;
  if (s.is_admin) for (const a of document.querySelectorAll("[data-admin]")) a.hidden = false;
  // el logo lleva a «/», que con la sesión iniciada es «Mis sesiones»; a quien administra, a la portada
  if (s.is_admin) for (const a of document.querySelectorAll('a.brand[href="/"], a.brand[href="/en/"]')) a.href += "?web=1";
  if (s.academy) for (const a of document.querySelectorAll("[data-academy]")) a.hidden = false;
  const css = document.createElement("style");
  css.textContent = `#logout { display: inline-flex; flex: none; align-items: center; min-height: 34px; padding: 0 14px; border-radius: 8px; cursor: pointer; white-space: nowrap;
    font: 600 14px/1 Geist, "Segoe UI", system-ui, sans-serif; color: #FFB4B6; background: rgba(229,72,77,.16); border: 1px solid #E5484D; }
    #logout:hover { color: #FFFFFF; background: #C93A3F; } #logout:focus-visible { outline: 2px solid #FFB4B6; outline-offset: 2px; }
    @media (max-width: 600px) { #logout { padding: 0 10px; font-size: 13px; } header .right .enter { display: none; } header:not(.top) .brand { flex: none; font-size: 0; } header .right .btn.main { white-space: nowrap; padding: 0 12px; } }`;
  document.head.append(css);
  const b = document.createElement("button");
  b.type = "button"; b.id = "logout"; b.textContent = en ? "Sign out" : "Cerrar sesión";
  b.onclick = async () => {
    b.disabled = true;
    try {
      const r = await fetch("/api/v1/auth/logout", {method: "POST", credentials: "same-origin", headers: {"X-Requested-With": "rkbx"}});
      if (!r.ok) throw new Error();
      location.href = (en ? "/en/" : "/") + (/\/mixlight(\/|$)/.test(location.pathname) ? "mixlight/" : "");
    } catch (e) { b.disabled = false; b.textContent = en ? "Try again" : "Vuelve a intentarlo"; }
  };
  head.append(b);
})();
