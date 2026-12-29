"use strict";
const LANG = document.documentElement.lang === "en" ? "en" : "es";
const LOCALE = LANG === "en" ? "en-GB" : "es-ES";
const $ = (id) => document.getElementById(id);
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));

async function api(method, path, body) {
  const opt = {method, headers: {"X-Requested-With": "rkbx", "X-Lang": LANG}, credentials: "same-origin"};
  if (body !== undefined) { opt.headers["Content-Type"] = "application/json"; opt.body = JSON.stringify(body); }
  let r, data = null;
  try { r = await fetch(path, opt); }
  catch (e) { throw new Error(LANG === "en" ? "Can't reach the server. Check your connection and try again." : "No hay conexión con el servidor. Comprueba tu internet y prueba otra vez."); }
  try { data = await r.json(); } catch (e) { data = null; }
  if (!r.ok) { const e = new Error((data && data.error) || (LANG === "en" ? `The server isn't responding (error ${r.status}). Try again in a moment.` : `El servidor no contesta (error ${r.status}). Prueba dentro de un momento.`)); e.status = r.status; e.data = data; throw e; }
  return data;
}

// Entrar y volver a esta misma página
function toLogin() { location.replace(`${LANG === "en" ? "/en/login" : "/entrar"}?next=${encodeURIComponent(location.pathname + location.search + location.hash)}`); }

function say(el, text, kind) { el.textContent = text || ""; el.className = "msg" + (kind ? " " + kind : ""); }

function fmtDur(s) {
  if (!s && s !== 0) return "–";
  s = Math.round(s);
  const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60;
  return h ? `${h} h ${String(m).padStart(2, "0")} min` : m ? `${m} min` : `${s} s`;
}
function fmtDate(iso) {
  if (!iso) return "–";
  const d = new Date(iso);
  return isNaN(d) ? String(iso).slice(0, 16).replace("T", " ") : d.toLocaleString(LOCALE, {dateStyle: "medium", timeStyle: "short"});
}
// Día sin hora («AAAA-MM-DD»), y lista de canciones de una lección (academias)
const fmtDay = (d) => new Date(d + "T12:00").toLocaleDateString(LOCALE, {day: "numeric", month: "short", ...(d.slice(0, 4) === String(new Date().getFullYear()) ? {} : {year: "numeric"})});
const songsHtml = (songs) => songs.map((s) => {
  const name = esc(s.artist ? `${s.artist} - ${s.title}` : s.title), web = s.url ? s.url.split("/")[2].replace(/^www\./, "") : "";
  return `<li><span>${s.url ? `<a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer nofollow">${name}</a> <span class="muted">${esc(web)}</span>` : name}</span><span class="muted">${[s.bpm, s.key].filter(Boolean).map(esc).join(" · ")}</span></li>`;
}).join("");
function fmtEur(v) { return (v || 0).toLocaleString(LOCALE, {style: "currency", currency: "EUR", ...(v ? {} : {maximumFractionDigits: 0})}); }
// Academias: precio por alumno según cuántos son (el del tramo vale para todos)
const seatPrice = (tiers, n) => tiers.reduce((p, t) => n >= t.from ? t.price_eur : p, tiers[0].price_eur);
// Promoción de lanzamiento: por cuánto se multiplica el precio de n plazas
const promoOff = (promo, n) => promo && n <= promo.max_seats ? 1 - promo.pct / 100 : 1;
// Tramo siguiente que sale más barato que n plazas (p. ej. 20 plazas cuestan menos que 19)
const cheaperSeats = (tiers, n) => tiers.map((t) => t.from).find((m) => m > n && m * seatPrice(tiers, m) < n * seatPrice(tiers, n) - .004) || 0;
// Ventana de pago de Paddle (se carga solo al ir a pagar). done: al completarse el pago
function loadPaddle(env, token, done, failText) {
  return new Promise((ok, fail) => {
    if (window.Paddle) return ok();
    const sc = document.createElement("script");
    sc.src = "https://cdn.paddle.com/paddle/v2/paddle.js";
    sc.onload = () => {
      if (env !== "production") Paddle.Environment.set("sandbox");
      Paddle.Initialize({token, eventCallback: (ev) => { if (ev.name === "checkout.completed") done(); }});
      ok();
    };
    sc.onerror = () => fail(new Error(failText));
    document.head.appendChild(sc);
  });
}
function fmtBytes(b) {
  const n = (v, max) => v.toLocaleString(LOCALE, {maximumFractionDigits: max});
  return b >= 1e9 ? n(b / 1e9, 2) + " GB" : b >= 1e6 || !b ? n((b || 0) / 1e6, 0) + " MB" : n(b / 1e3, 0) + " kB";
}
