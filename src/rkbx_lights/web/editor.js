// Mixlight — editor de efectos y subescenas (web). Página `efectos/` (CLAUDE.md §19).
//
// - Línea de tiempo del tema: frases/secciones (papel), energía de graves/medios/agudos, trozos
//   con subescena y eventos. Rueda = desplazar, Ctrl+rueda = zoom, arrastrar = elegir un trozo
//   (se ajusta al compás; Mayús = al beat), clic en un evento = editarlo, doble clic = ir ahí.
// - Vista previa en el escenario 3D (stage3d.js + fx.js: lo mismo que harán las tiras) con el
//   audio del tema (en el PC) o con un reloj al BPM del tema.
// - Subescenas: capas de efectos en sus zonas, en beats relativos (medio beat de resolución en la
//   rejilla), que se repiten en el trozo elegido. Misma lógica que `LightShow.timeline()` (show.py).
//
// API (relativa, igual en el PC y en el servidor): ../api/info, catalog, layout, tracks,
// analysis/<id>, show/<id> (GET/PUT, POST …/regenerate), scenes (GET/PUT), audio/<id>, send.

import { createStage } from "./stage3d.js";
import { fillDefaults } from "./layout.js";
import { ask, setLang } from "./i18n.js";

const $ = (s) => document.querySelector(s);
const el = (tag, attrs = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") e.className = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (v === true) e.setAttribute(k, "");
    else if (v !== false && v != null) e.setAttribute(k, v);
  }
  for (const k of kids.flat()) if (k != null) e.append(k.nodeType ? k : document.createTextNode(String(k)));
  return e;
};

// --- idioma -------------------------------------------------------------------------------
const EN = {
  "Ver como DJ": "View as DJ", "Ver como espectador": "View from the crowd", "Salir de esta vista": "Leave this view",
  "Editor de efectos": "Effects editor", "Rehacer automático": "Rebuild automatic", "Guardar": "Save",
  "Temas": "Tracks", "Buscar artista o título": "Search artist or title", "También en las luces": "Also on the lights",
  "Todo": "All", "Vista previa en tu escenario": "Preview on your stage", "Evento": "Event", "Subescenas": "Sub-scenes",
  "Elige un tema de la lista.": "Pick a track from the list.",
  "No hay temas con análisis de Rekordbox.": "No tracks with a Rekordbox analysis.",
  "Aquí se editan los efectos de tus temas con Mixlight abierto en tu PC (Luces → Efectos…). En la web puedes ver la sesión de ejemplo en la vista previa.":
    "Here you edit your tracks' effects with Mixlight open on your PC (Lights → Effects…). On the web you can watch the example session in the preview.",
  "Cargando…": "Loading…", "Guardado": "Saved", "Cambios sin guardar": "Unsaved changes", "Error": "Error",
  "Compás": "Bar", "Beat": "Beat", "Efecto": "Effect", "(ninguno)": "(none)", "Zonas": "Zones", "Nombre": "Name",
  "Probar": "Try", "Duplicar": "Duplicate", "Borrar": "Delete", "Añadir evento aquí": "Add event here",
  "Haz clic en un evento de la línea de tiempo para editarlo, o añade uno donde está el cursor.":
    "Click an event on the timeline to edit it, or add one at the cursor.",
  "Generado por una subescena: edítalo en Subescenas.": "Made by a sub-scene: edit it under Sub-scenes.",
  "todas": "all", "impares": "odd", "pares": "even", "tira": "strip", "parte": "part", "otras…": "other…",
  "Trozos con subescena": "Sections with a sub-scene", "Nueva subescena con la selección": "New sub-scene from the selection",
  "Usar en la selección": "Use on the selection", "Arrastra en la línea de tiempo para elegir un trozo.":
    "Drag on the timeline to pick a section.", "Selección": "Selection", "compases": "bars",
  "Subescena": "Sub-scene", "Duración (beats)": "Length (beats)", "Capa": "Layer", "Añadir capa": "Add layer",
  "Quitar capa": "Remove layer", "Probar en bucle": "Loop preview", "Parar": "Stop",
  "Guardar en la biblioteca": "Save to library", "Biblioteca": "Library", "Añadir a este tema": "Add to this track",
  "Clic: poner o elegir un paso · clic derecho: quitarlo": "Click: add or pick a step · right-click: remove it",
  "Paso": "Step", "Quitar paso": "Remove step", "Ir": "Go", "Desde": "From", "Hasta": "To", "Quitar": "Remove",
  "Sin subescenas todavía.": "No sub-scenes yet.", "Biblioteca vacía.": "Library empty.",
  "Guardada en la biblioteca": "Saved to the library", "Rehecho con el análisis y las reglas (sin guardar)":
    "Rebuilt from the analysis and rules (not saved)", "¿Descartar los cambios sin guardar?": "Discard unsaved changes?",
  "Sin audio: la vista previa sigue el BPM del tema": "No audio: the preview follows the track's BPM",
  "Intro": "Intro", "Groove": "Groove", "Pico": "Peak", "Breakdown": "Breakdown", "Subida": "Build-up", "Drop": "Drop", "Outro": "Outro",
  // partes de un tema (PART_NAMES de catalog.py)
  "Drop suave": "Soft drop", "Drop medio": "Medium drop", "Drop fuerte": "Hard drop", "Pico suave": "Soft peak", "Pico medio": "Medium peak",
  "Pico fuerte": "Hard peak", "Apagón": "Blackout", "Pre-drop": "Pre-drop", "Minidrop": "Mini-drop", "Golpe": "Hit", "Golpes": "Hits",
  "Volumen bajo": "Low volume", "Reposo": "Idle", "Efecto básico": "Basic effect",
  "Editar": "Edit", "Subescena nueva": "New sub-scene",
};
let LANG = "es";
const t = (s) => (LANG === "en" && EN[s]) || s;
const partName = (s) => (s || "").replace(/^.+?(?= \(| · |$)/, t);      // «Pico fuerte (Chorus)» → «Hard peak (Chorus)»

// --- estado -------------------------------------------------------------------------------
const S = {
  info: {}, catalog: null, fx: [], bg: new Set(), tracks: [], track: null, analysis: null,
  show: null, dirty: false, sel: null, range: null, view: { start: 0, ppb: 4 }, beats: [], bars: "",
  playing: false, clock0: 0, pos0: 0, lastBeat: null, stage: null, layout: null, library: [],
  sceneEdit: null, stepSel: null, loop: null, brush: { fx: "flash", params: {} }, toLights: false,
};
const ROLE_COLORS = { intro: "#5b4a2e", groove: "#7a4f17", peak: "#c98612", breakdown: "#33405c",
  buildup: "#b8561a", drop: "#c22a22", outro: "#4d3f2f" };

// En el PC la app abre la página con ?t=<token> (como common.js): se envía en X-Mixlight-Token. En la
// nube, X-Requested-With: rkbx (lo pide el servidor en los PUT/POST con cookie).
function token() {
  const q = new URLSearchParams(location.search).get("t");
  try { if (q) sessionStorage.setItem("mixlight-token", q); return q || sessionStorage.getItem("mixlight-token") || ""; }
  catch { return q || ""; }
}
async function api(path, opts = {}) {
  const headers = { "Content-Type": "application/json", "X-Requested-With": "rkbx", ...(opts.headers || {}) };
  const tk = token(); if (tk) headers["X-Mixlight-Token"] = tk;
  const r = await ask("../api/" + path, { credentials: "same-origin", ...opts, headers });
  return r.json().catch(() => null);
}
function status(msg, err = false) { const s = $("#status"); s.textContent = msg || ""; s.classList.toggle("err", err); }
function setDirty(d = true) { S.dirty = d; $("#btnSave").disabled = !S.show || !d; status(d ? t("Cambios sin guardar") : ""); }

// --- beats ↔ segundos ---------------------------------------------------------------------
function beatTime(b) {
  const B = S.beats; if (!B.length) return 0;
  const i = Math.max(0, Math.min(B.length - 1, Math.floor(b) - 1)), f = b - Math.floor(b);
  if (!f) return B[i];
  const step = i + 1 < B.length ? B[i + 1] - B[i] : (i > 0 ? B[i] - B[i - 1] : 0.5);
  return B[i] + f * step;
}
function timeBeat(sec) {
  const B = S.beats; if (!B.length) return 1;
  let lo = 0, hi = B.length - 1;
  if (sec <= B[0]) return 1 + (sec - B[0]) / ((B[1] - B[0]) || 0.5);
  while (lo < hi) { const m = (lo + hi + 1) >> 1; if (B[m] <= sec) lo = m; else hi = m - 1; }
  const step = lo + 1 < B.length ? B[lo + 1] - B[lo] : (B[lo] - B[lo - 1]) || 0.5;
  return lo + 1 + (sec - B[lo]) / step;
}
const nBeats = () => S.beats.length;
function barOf(b) {   // «c. 12 · 3»
  const bi = Math.floor(b);
  let bar = 0;
  for (let i = 0; i < bi && i < S.bars.length; i++) if (S.bars[i] === "1") bar++;
  return `${bar}.${S.bars[bi - 1] || 1}`;
}
function snap(b, toBeat) {
  b = Math.max(1, Math.min(nBeats() + 1, Math.round(b)));
  if (toBeat) return b;
  for (let d = 0; d < 4; d++) {
    if (S.bars[b - 1 - d] === "1") return b - d;
    if (S.bars[b - 1 + d] === "1") return b + d;
  }
  return b;
}
const bpm = () => (S.track && S.track.bpm) || (S.beats.length > 1 ? 60 * (S.beats.length - 1) / (S.beats.at(-1) - S.beats[0]) : 120);

// --- línea de tiempo (lo mismo que LightShow.timeline en show.py) --------------------------
function expandTimeline(show) {
  const base = [...show.events].sort((a, b) => a.beat - b.beat);
  const sceneOf = (id) => show.scenes.find((s) => s.id === id);
  const clips = show.clips.filter((c) => c.end > c.start && sceneOf(c.scene)).sort((a, b) => a.start - b.start);
  if (!clips.length) return base.filter((e) => e.fx);
  const covered = (b) => clips.some((c) => c.start <= b && b < c.end);
  const out = base.filter((e) => e.source === "manual" || !covered(e.beat));
  for (const c of clips) {
    const sc = sceneOf(c.scene);
    for (let k = 0; k < 4096; k++) {
      const origin = c.start + k * sc.length_beats;
      if (origin >= c.end) break;
      for (const ly of sc.layers) for (const st of ly.steps) {
        const b = origin + st.at;
        if (b >= c.end || !st.fx) continue;
        const params = { ...st.params }; if (params.zones == null) params.zones = ly.zones;
        out.push({ beat: b, label: c.label || sc.name, source: "scene", fx: st.fx, params });
      }
    }
    const bg = base.filter((e) => e.beat < c.end && e.fx && e.source !== "manual" && S.bg.has(e.fx));
    if (bg.length && !base.some((e) => e.beat === c.end) && !covered(c.end)) {
      const last = bg.at(-1);
      out.push({ beat: c.end, label: last.label, source: "scene_end", fx: last.fx,
                 params: ["melody", "kicks"].includes(last.fx) ? { ...last.params, phase: c.end - last.beat } : { ...last.params } });
    }
  }
  return out.filter((e) => e.fx).sort((a, b) => a.beat - b.beat);
}

// --- dibujo de la línea de tiempo -----------------------------------------------------------
const cv = $("#tl"), ctx = cv.getContext("2d");
const ROW = { ruler: [0, 18], sec: [20, 42], energy: [44, 132], clips: [136, 160], ev: [166, 196], sc: [200, 226] };
const bx = (b) => (b - S.view.start) * S.view.ppb;
const xb = (x) => x / S.view.ppb + S.view.start;
function fxColor(fx) { let h = 0; for (const c of fx || "") h = (h * 31 + c.charCodeAt(0)) % 360; return `hsl(${h} 85% 60%)`; }

function draw() {
  const dpr = window.devicePixelRatio || 1, w = cv.clientWidth, h = cv.clientHeight;
  if (cv.width !== w * dpr || cv.height !== h * dpr) { cv.width = w * dpr; cv.height = h * dpr; }
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);
  if (!S.analysis) return;
  const a = S.analysis, b0 = Math.max(1, Math.floor(S.view.start)), b1 = Math.min(nBeats(), Math.ceil(xb(w)));
  ctx.font = "11px " + getComputedStyle(document.body).getPropertyValue("--ml-font-mono");
  // compases
  const every = S.view.ppb * 4 < 18 ? (S.view.ppb * 16 < 18 ? 64 : 16) : 4;
  let bar = 0;
  for (let i = 0; i < b1; i++) {
    if (S.bars[i] !== "1") continue;
    bar++;
    const b = i + 1; if (b < b0) continue;
    if ((bar - 1) % (every / 4)) continue;
    const x = bx(b);
    ctx.fillStyle = "#26262B"; ctx.fillRect(x, ROW.ruler[1], 1, h - ROW.ruler[1]);
    ctx.fillStyle = "#8A8A93"; ctx.fillText(String(bar), x + 3, 12);
  }
  // secciones
  for (const s of a.sections || []) {
    const x0 = bx(s.start), x1 = bx(s.end); if (x1 < 0 || x0 > w) continue;
    ctx.fillStyle = ROLE_COLORS[s.role] || "#444"; ctx.fillRect(x0, ROW.sec[0], x1 - x0 - 1, ROW.sec[1] - ROW.sec[0]);
    ctx.fillStyle = "#EDEDEF";
    if (x1 - x0 > 40) ctx.fillText(t(s.name.split(" (")[0]) + (s.label ? ` · ${s.label}` : ""), Math.max(x0, 0) + 4, ROW.sec[0] + 15);
  }
  // energía por banda
  const bands = a.bands || {}, eh = ROW.energy[1] - ROW.energy[0];
  for (const [k, col] of [["high", "rgba(255,231,194,.55)"], ["mid", "rgba(255,154,108,.7)"], ["low", "rgba(240,99,47,.95)"]]) {
    const v = bands[k]; if (!v) continue;
    ctx.beginPath(); ctx.strokeStyle = col; ctx.lineWidth = k === "low" ? 1.6 : 1;
    const step = Math.max(1, Math.floor(1 / S.view.ppb));
    for (let b = b0; b <= b1; b += step) {
      const y = ROW.energy[1] - (v[b - 1] || 0) * eh;
      b === b0 ? ctx.moveTo(bx(b), y) : ctx.lineTo(bx(b), y);
    }
    ctx.stroke();
  }
  for (const m of a.minidrops || []) { ctx.fillStyle = "rgba(0,0,0,.55)"; ctx.fillRect(bx(m.start), ROW.energy[0], bx(m.returns) - bx(m.start), eh); }
  // trozos con subescena
  S.show.clips.forEach((c, i) => {
    const sc = S.show.scenes.find((s) => s.id === c.scene), x0 = bx(c.start), x1 = bx(c.end);
    const on = S.sel && S.sel.type === "clip" && S.sel.i === i;
    ctx.fillStyle = on ? "rgba(240,99,47,.55)" : "rgba(240,99,47,.25)";
    ctx.fillRect(x0, ROW.clips[0], x1 - x0, ROW.clips[1] - ROW.clips[0]);
    ctx.strokeStyle = "#F0632F"; ctx.strokeRect(x0 + .5, ROW.clips[0] + .5, x1 - x0 - 1, ROW.clips[1] - ROW.clips[0] - 1);
    // repeticiones
    if (sc) for (let o = c.start + sc.length_beats; o < c.end; o += sc.length_beats) { ctx.fillStyle = "#F0632F88"; ctx.fillRect(bx(o), ROW.clips[0], 1, 24); }
    ctx.fillStyle = "#1a1005";
    if (x1 - x0 > 30) ctx.fillText((sc ? sc.name : c.scene), Math.max(x0, 0) + 4, ROW.clips[0] + 16);
  });
  // eventos del archivo (triángulos) y los que salen de subescenas (marcas)
  const covered = (b) => S.show.clips.some((c) => c.start <= b && b < c.end);
  S.show.events.forEach((e, i) => {
    const x = bx(e.beat); if (x < -8 || x > w + 8) return;
    const on = S.sel && S.sel.type === "event" && S.sel.i === i;
    const muted = !e.fx || (e.source !== "manual" && covered(e.beat));
    ctx.globalAlpha = muted ? 0.3 : 1;
    ctx.fillStyle = e.fx ? fxColor(e.fx) : "#777";
    ctx.beginPath(); ctx.moveTo(x, ROW.ev[0]); ctx.lineTo(x + 7, ROW.ev[1]); ctx.lineTo(x - 7, ROW.ev[1]); ctx.fill();
    if (e.source === "manual") { ctx.strokeStyle = "#fff"; ctx.stroke(); }
    if (on) { ctx.strokeStyle = "#F5F5F2"; ctx.lineWidth = 2; ctx.strokeRect(x - 9, ROW.ev[0] - 2, 18, ROW.ev[1] - ROW.ev[0] + 4); ctx.lineWidth = 1; }
    ctx.globalAlpha = 1;
  });
  for (const e of S.timeline) {
    if (e.source !== "scene") continue;
    const x = bx(e.beat); if (x < 0 || x > w) continue;
    ctx.fillStyle = fxColor(e.fx); ctx.fillRect(x - 1, ROW.sc[0], 2, ROW.sc[1] - ROW.sc[0]);
  }
  // selección de trozo
  if (S.range) {
    const [r0, r1] = S.range;
    ctx.fillStyle = "rgba(255,231,194,.12)"; ctx.fillRect(bx(r0), ROW.ruler[1], bx(r1) - bx(r0), h);
    ctx.strokeStyle = "#F5F5F2"; ctx.setLineDash([4, 3]); ctx.strokeRect(bx(r0) + .5, ROW.ruler[1] + .5, bx(r1) - bx(r0), h - ROW.ruler[1] - 1); ctx.setLineDash([]);
  }
  // cursor
  const pb = curBeat();
  if (pb != null) { const x = bx(pb); ctx.fillStyle = "#ff3b30"; ctx.fillRect(x - 1, 0, 2, h); }
}

// --- reproducción ---------------------------------------------------------------------------
const audio = $("#audio");
let audioOk = false;
function curTime() {
  if (audioOk) return audio.currentTime;
  return S.playing ? S.pos0 + (performance.now() - S.clock0) / 1000 : S.pos0;
}
function curBeat() { return S.analysis ? timeBeat(curTime()) : null; }
function resolve(params) {
  const out = {};
  for (const [k, v] of Object.entries(params || {})) out[k] = v === "live" ? Math.round(bpm() * 10) / 10 : v;
  return out;
}
// `at`: beat en el que se manda, si es más tarde que el del evento (los efectos que siguen el tema se ponen en su sitio)
function fire(e, at) {
  const cmd = { fx: e.fx, ...resolve(e.params) };
  if (at != null && ["melody", "kicks"].includes(e.fx)) cmd.phase = (cmd.phase || 0) + Math.max(0, at - e.beat);
  if (S.stage) S.stage.applyCommand(cmd);
  if (S.toLights && S.info.can_send) api("send", { method: "POST", body: JSON.stringify(cmd) }).catch(() => {});
}
function resync() {
  // Al saltar: el último efecto de fondo y lo último de cada capa de subescena antes del cursor.
  const b = curBeat(); if (b == null) return;
  const before = S.timeline.filter((e) => e.beat <= b);
  const lastBg = [...before].reverse().find((e) => S.bg.has(e.fx) && e.source !== "scene");
  if (lastBg) fire(lastBg, b);
  const clip = S.show.clips.find((c) => c.start <= b && b < c.end);
  if (clip) {
    const seen = new Set();
    for (const e of [...before].reverse()) {
      if (e.source !== "scene" || e.beat < clip.start) continue;
      const z = String(e.params.zones);
      if (!seen.has(z)) { seen.add(z); fire(e, b); }
    }
  }
  S.lastBeat = b;
}
function play() {
  if (!S.analysis) return;
  stopLoop();
  S.playing = true;
  if (audioOk) audio.play().catch(() => { audioOk = false; S.clock0 = performance.now(); });
  else S.clock0 = performance.now();
  resync();
  $("#btnPlay").textContent = "❚❚";
}
function pause() {
  if (audioOk) audio.pause(); else S.pos0 = curTime();
  S.playing = false; $("#btnPlay").textContent = "▶";
}
function seekBeat(b) {
  const sec = Math.max(0, beatTime(Math.max(1, b)));
  if (audioOk) audio.currentTime = sec;
  S.pos0 = sec; S.clock0 = performance.now();
  resync();
}
function tick() {
  if (S.playing && S.analysis) {
    const b = curBeat();
    if (S.lastBeat != null && b >= S.lastBeat && b - S.lastBeat < 8) {
      for (const e of S.timeline) if (e.beat > S.lastBeat && e.beat <= b) fire(e);
    } else if (S.lastBeat != null) resync();
    S.lastBeat = b;
    const w = cv.clientWidth, x = bx(b);
    if (x > w * 0.85 || x < 0) S.view.start = b - (w * 0.15) / S.view.ppb;
    if (nBeats() && b > nBeats() + 4) { pause(); seekBeat(1); }
  }
  if (S.analysis) {
    const sec = curTime(), b = curBeat();
    $("#clock").textContent = `${Math.floor(sec / 60)}:${(sec % 60).toFixed(1).padStart(4, "0")} · ${t("Compás")} ${barOf(Math.max(1, b))}`;
  }
  draw();
  requestAnimationFrame(tick);
}

// --- interacción con la línea de tiempo -----------------------------------------------------
let drag = null;
cv.addEventListener("wheel", (ev) => {
  if (!S.analysis) return;
  ev.preventDefault();
  if (ev.ctrlKey || ev.metaKey) {
    const b = xb(ev.offsetX), k = ev.deltaY < 0 ? 1.25 : 0.8;
    S.view.ppb = Math.max(cv.clientWidth / (nBeats() + 8), Math.min(60, S.view.ppb * k));
    S.view.start = b - ev.offsetX / S.view.ppb;
  } else S.view.start += (ev.deltaY + ev.deltaX) / S.view.ppb * 0.5;
  S.view.start = Math.max(-4, Math.min(nBeats(), S.view.start));
}, { passive: false });
function hitEvent(x, y) {
  if (y < ROW.ev[0] - 4 || y > ROW.ev[1] + 4) return -1;
  let best = -1, bd = 9;
  S.show.events.forEach((e, i) => { const d = Math.abs(bx(e.beat) - x); if (d < bd) { bd = d; best = i; } });
  return best;
}
function hitClip(x, y) {
  if (y < ROW.clips[0] || y > ROW.clips[1]) return -1;
  const b = xb(x);
  return S.show.clips.findIndex((c) => c.start <= b && b < c.end);
}
cv.addEventListener("mousedown", (ev) => {
  if (!S.analysis) return;
  const ei = hitEvent(ev.offsetX, ev.offsetY);
  if (ei >= 0) { S.sel = { type: "event", i: ei }; S.range = null; showTab("event"); renderEvent(); return; }
  const ci = hitClip(ev.offsetX, ev.offsetY);
  if (ci >= 0) { S.sel = { type: "clip", i: ci }; const c = S.show.clips[ci]; S.range = [c.start, c.end]; S.sceneEdit = c.scene; showTab("scene"); renderScenes(); return; }
  drag = { b: xb(ev.offsetX), moved: false, shift: ev.shiftKey };
});
cv.addEventListener("mousemove", (ev) => {
  const tip = $("#tlTip");
  if (S.analysis) {
    const b = Math.max(1, xb(ev.offsetX)), sec = beatTime(b);
    const s = (S.analysis.sections || []).find((x) => x.start <= b && b < x.end);
    tip.textContent = `${t("Compás")} ${barOf(b)} · ${Math.floor(sec / 60)}:${(sec % 60).toFixed(1).padStart(4, "0")}${s ? " · " + t(s.name.split(" (")[0]) : ""}`;
    tip.style.display = "block"; tip.style.left = Math.min(ev.offsetX + 12, cv.clientWidth - 200) + "px"; tip.style.top = (ev.offsetY + 14) + "px";
  }
  if (!drag) return;
  const b = xb(ev.offsetX);
  if (Math.abs(b - drag.b) * S.view.ppb > 4) drag.moved = true;
  if (drag.moved) {
    const a0 = snap(Math.min(drag.b, b), drag.shift || ev.shiftKey), a1 = snap(Math.max(drag.b, b), drag.shift || ev.shiftKey);
    S.range = a1 > a0 ? [a0, a1] : null;
  }
});
cv.addEventListener("mouseleave", () => { $("#tlTip").style.display = "none"; });
window.addEventListener("mouseup", () => {
  if (!drag) return;
  if (!drag.moved) { S.range = null; S.sel = null; seekBeat(drag.b); renderEvent(); }
  else { showTab("scene"); renderScenes(); }
  drag = null;
});

// --- panel del evento ------------------------------------------------------------------------
function fxOptions(current) {
  const sel = el("select");
  sel.append(el("option", { value: "" }, t("(ninguno)")));
  for (const f of S.fx) sel.append(el("option", { value: f.id, selected: f.id === current }, f.name));
  if (current && !S.fx.some((f) => f.id === current)) sel.append(el("option", { value: current, selected: true }, current));
  return sel;
}
function parseVal(v) {
  if (v === "" || v == null) return undefined;
  if (v === "true") return true; if (v === "false") return false;
  return /^-?\d+(\.\d+)?$/.test(v) ? Number(v) : v;
}
function zonesInput(value, onChange) {
  const strips = (S.layout && S.layout.strips) ? S.layout.strips.length : 3;
  const maxSeg = (S.layout && S.layout.strips) ? Math.max(1, ...S.layout.strips.map((s) => s.segments || 1)) : 3;
  const opts = [["all", t("todas")], ["odd", t("impares")], ["even", t("pares")]];
  for (let i = 1; i <= strips; i++) opts.push([`strip:${i}`, `${t("tira")} ${i}`]);
  for (let i = 1; i <= maxSeg; i++) opts.push([`section:${i}`, `${t("parte")} ${i}`]);
  const v = value == null ? "all" : String(value);
  const sel = el("select");
  for (const [k, n] of opts) sel.append(el("option", { value: k, selected: k === v }, n));
  const custom = el("input", { value: opts.some(([k]) => k === v) ? "" : v, placeholder: "1,5,9", style: "width:80px" });
  sel.append(el("option", { value: "__c", selected: !opts.some(([k]) => k === v) }, t("otras…")));
  custom.hidden = sel.value !== "__c";
  sel.addEventListener("change", () => { custom.hidden = sel.value !== "__c"; if (sel.value !== "__c") onChange(sel.value); });
  custom.addEventListener("change", () => onChange(custom.value.trim() || "all"));
  return el("span", { class: "row", style: "margin:0" }, sel, custom);
}
function paramsEditor(fx, params, onChange) {
  const def = (S.fx.find((f) => f.id === fx) || {}).params || {};
  const keys = [...new Set([...Object.keys(def), ...Object.keys(params)])].filter((k) => k !== "zones");
  const box = el("div", { class: "params" });
  for (const k of keys) {
    const cur = params[k] !== undefined ? params[k] : "";
    const inp = el("input", { value: cur === "" ? "" : String(cur), placeholder: def[k] !== undefined ? String(def[k]) : "" });
    inp.addEventListener("change", () => { const v = k === "levels" ? inp.value.trim() || undefined : parseVal(inp.value.trim()); if (v === undefined) delete params[k]; else params[k] = v; onChange(); });
    box.append(el("label", { class: "f" }, k, inp));
  }
  const zl = el("label", { class: "f", style: "grid-column: 1 / -1" }, t("Zonas"),
    zonesInput(params.zones, (z) => { if (z === "all") delete params.zones; else params.zones = z; onChange(); }));
  box.append(zl);
  return box;
}
function renderEvent() {
  const pane = $("#paneEvent"); pane.replaceChildren();
  if (!S.show) { pane.append(el("p", { class: "muted" }, t("Elige un tema de la lista."))); return; }
  const at = Math.max(1, Math.round(curBeat() || 1));
  if (!S.sel || S.sel.type !== "event") {
    pane.append(el("p", { class: "muted" }, t("Haz clic en un evento de la línea de tiempo para editarlo, o añade uno donde está el cursor.")),
      el("button", { "data-icon": "plus", onclick: () => {
        S.show.events.push({ beat: at, label: "", source: "manual", fx: S.brush.fx, params: { ...S.brush.params } });
        S.sel = { type: "event", i: S.show.events.length - 1 }; changed(); renderEvent();
      } }, t("Añadir evento aquí") + ` (${t("Compás")} ${barOf(at)})`));
    return;
  }
  const e = S.show.events[S.sel.i]; if (!e) { S.sel = null; return renderEvent(); }
  const beat = el("input", { type: "number", min: 1, max: nBeats(), value: e.beat });
  beat.addEventListener("change", () => { e.beat = Math.max(1, Math.min(nBeats(), parseInt(beat.value) || 1)); delete e.params.levels; e.source = "manual"; changed(); renderEvent(); });
  const label = el("input", { value: partName(e.label) });
  label.addEventListener("change", () => { e.label = label.value; changed(); });
  const fxSel = fxOptions(e.fx);
  fxSel.addEventListener("change", () => { e.fx = fxSel.value || null; delete e.params.levels; e.source = "manual"; changed(); renderEvent(); });
  pane.append(
    el("h2", {}, t("Evento")),
    el("p", { class: "muted" }, `${t("Compás")} ${barOf(e.beat)} · ${e.source}`),
    el("div", { class: "row" }, el("label", { class: "f" }, t("Beat"), beat), el("label", { class: "f", style: "flex:1" }, t("Nombre"), label)),
    el("label", { class: "f" }, t("Efecto"), fxSel));
  if (e.fx) pane.append(el("h3", {}, "Parámetros"), paramsEditor(e.fx, e.params, () => { e.source = "manual"; S.brush = { fx: e.fx, params: { ...e.params } }; changed(); }));
  pane.append(el("div", { class: "row", style: "margin-top:12px" },
    el("button", { onclick: () => e.fx && fire(e) }, t("Probar")),
    el("button", { onclick: () => { seekBeat(e.beat); } }, t("Ir")),
    el("button", { onclick: () => { S.show.events.push({ ...e, params: { ...e.params, levels: undefined }, beat: Math.min(nBeats(), e.beat + 4), source: "manual" }); S.sel = { type: "event", i: S.show.events.length - 1 }; changed(); renderEvent(); } }, t("Duplicar")),
    el("button", { class: "danger", onclick: () => { S.show.events.splice(S.sel.i, 1); S.sel = null; changed(); renderEvent(); } }, t("Borrar"))));
}

// --- panel de subescenas ---------------------------------------------------------------------
let sceneCounter = 1;
function newSceneId() {
  const ids = new Set([...S.show.scenes, ...S.library].map((s) => s.id));
  let id; do { id = `sc${Date.now().toString(36)}${sceneCounter++}`; } while (ids.has(id));
  return id;
}
function addClipFor(sceneId) {
  if (!S.range) return;
  const [a, b] = S.range;
  S.show.clips = S.show.clips.filter((c) => c.end <= a || c.start >= b);   // un trozo nuevo tapa a los que pisa
  S.show.clips.push({ scene: sceneId, start: a, end: b, label: "" });
  S.sel = { type: "clip", i: S.show.clips.length - 1 };
}
function renderScenes() {
  const pane = $("#paneScene"); pane.replaceChildren();
  if (!S.show) { pane.append(el("p", { class: "muted" }, t("Elige un tema de la lista."))); return; }
  // selección
  pane.append(el("h2", {}, t("Subescenas")));
  if (S.range) {
    const [a, b] = S.range, bars = (b - a) / 4;
    const useSel = el("select");
    for (const sc of S.show.scenes) useSel.append(el("option", { value: sc.id }, sc.name));
    pane.append(el("p", {}, el("span", { class: "pill" }, `${t("Selección")}: ${t("Compás")} ${barOf(a)} → ${barOf(b)} · ${bars % 1 ? (b - a) + " beats" : bars + " " + t("compases")}`)),
      el("div", { class: "row" },
        el("button", { class: "primary", "data-icon": "plus", onclick: () => {
          const len = Math.min(16, Math.max(1, b - a));
          const sc = { id: newSceneId(), name: `${t("Subescena")} ${S.show.scenes.length + 1}`, length_beats: len,
            layers: [{ name: `${t("Capa")} 1`, zones: "odd", steps: [{ at: 0, fx: "chase", params: { color: "$primary", bpm: "live" } }] },
                     { name: `${t("Capa")} 2`, zones: "even", steps: Array.from({ length: Math.ceil(len) }, (_, i) => ({ at: i, fx: "flash", params: { color: "blanco", dur_ms: 120 } })) }] };
          S.show.scenes.push(sc); addClipFor(sc.id); S.sceneEdit = sc.id; changed(); renderScenes();
        } }, t("Nueva subescena con la selección")),
        S.show.scenes.length ? el("span", { class: "row", style: "margin:0" }, useSel, el("button", { onclick: () => { addClipFor(useSel.value); S.sceneEdit = useSel.value; changed(); renderScenes(); } }, t("Usar en la selección"))) : null));
  } else pane.append(el("p", { class: "muted" }, t("Arrastra en la línea de tiempo para elegir un trozo.")));
  // trozos
  pane.append(el("h3", {}, t("Trozos con subescena")));
  if (!S.show.clips.length) pane.append(el("p", { class: "muted" }, t("Sin subescenas todavía.")));
  const ul = el("ul", { class: "list" });
  S.show.clips.forEach((c, i) => {
    const sc = S.show.scenes.find((s) => s.id === c.scene);
    const from = el("input", { type: "number", value: c.start, min: 1, title: t("Desde") });
    const to = el("input", { type: "number", value: c.end, min: 2, title: t("Hasta") });
    from.addEventListener("change", () => { c.start = Math.max(1, parseInt(from.value) || 1); if (c.end <= c.start) c.end = c.start + 4; changed(); renderScenes(); });
    to.addEventListener("change", () => { c.end = Math.max(c.start + 1, parseInt(to.value) || c.start + 4); changed(); renderScenes(); });
    ul.append(el("li", { style: S.sel && S.sel.type === "clip" && S.sel.i === i ? "background:var(--ml-amber-soft)" : "" },
      el("span", { class: "n" }, `${sc ? sc.name : c.scene} · ${t("Compás")} ${barOf(c.start)}`), from, "→", to,
      el("button", { class: "ghost", onclick: () => { seekBeat(c.start); S.sceneEdit = c.scene; S.sel = { type: "clip", i }; renderScenes(); } }, t("Editar")),
      el("button", { class: "ghost danger", "data-icon": "bin", title: t("Quitar"), "aria-label": t("Quitar"), onclick: () => { S.show.clips.splice(i, 1); S.sel = null; changed(); renderScenes(); } })));
  });
  pane.append(ul);
  // editor de la subescena elegida
  const sc = S.show.scenes.find((s) => s.id === S.sceneEdit);
  if (sc) pane.append(sceneEditor(sc));
  // biblioteca
  pane.append(el("h3", {}, t("Biblioteca")));
  if (!S.library.length) pane.append(el("p", { class: "muted" }, t("Biblioteca vacía.")));
  const lib = el("ul", { class: "list" });
  for (const ls of S.library) lib.append(el("li", {}, el("span", { class: "n" }, `${ls.name} · ${ls.length_beats} beats`),
    el("button", { class: "ghost", onclick: () => {
      const copy = JSON.parse(JSON.stringify(ls));
      if (S.show.scenes.some((s) => s.id === copy.id)) copy.id = newSceneId();
      S.show.scenes.push(copy); if (S.range) addClipFor(copy.id); S.sceneEdit = copy.id; changed(); renderScenes();
    } }, t("Añadir a este tema"))));
  pane.append(lib);
}
function sceneEditor(sc) {
  const box = el("div", { style: "border-top:1px solid var(--ml-line); margin-top:12px; padding-top:8px" });
  const name = el("input", { value: sc.name });
  name.addEventListener("change", () => { sc.name = name.value || sc.name; changed(); });
  const len = el("input", { type: "number", min: 1, max: 64, step: 1, value: sc.length_beats });
  len.addEventListener("change", () => { sc.length_beats = Math.max(1, Math.min(64, parseFloat(len.value) || 4)); changed(); renderScenes(); });
  box.append(el("h3", {}, t("Subescena")),
    el("div", { class: "row" }, el("label", { class: "f", style: "flex:1" }, t("Nombre"), name), el("label", { class: "f" }, t("Duración (beats)"), len)),
    el("p", { class: "muted" }, t("Clic: poner o elegir un paso · clic derecho: quitarlo")));
  const cells = Math.round(sc.length_beats * 2);
  sc.layers.forEach((ly, li) => {
    const lname = el("input", { value: ly.name || `${t("Capa")} ${li + 1}`, style: "flex:1" });
    lname.addEventListener("change", () => { ly.name = lname.value; changed(); });
    const grid = el("div", { class: "grid", style: `grid-template-columns: repeat(${cells}, minmax(14px, 1fr))` });
    for (let c = 0; c < cells; c++) {
      const at = c / 2, step = ly.steps.find((s) => Math.abs(s.at - at) < 1e-6);
      const on = S.stepSel && S.stepSel.li === li && step && S.stepSel.step === step;
      const cell = el("div", { class: `cell${step ? " on" : ""}${c % 8 === 0 ? " bar" : ""}${on ? " sel" : ""}`,
        title: `${t("Beat")} ${at + 1}${step ? " · " + step.fx : ""}`,
        style: step ? `background:${fxColor(step.fx)}` : "" });
      cell.addEventListener("click", () => {
        if (step) S.stepSel = { li, step };
        else { const ns = { at, fx: S.brush.fx, params: { ...S.brush.params } }; ly.steps.push(ns); S.stepSel = { li, step: ns }; changed(); }
        renderScenes();
      });
      cell.addEventListener("contextmenu", (ev) => { ev.preventDefault(); if (step) { ly.steps.splice(ly.steps.indexOf(step), 1); S.stepSel = null; changed(); renderScenes(); } });
      grid.append(cell);
    }
    box.append(el("div", { class: "layer" },
      el("div", { class: "row", style: "margin:0" }, lname,
        zonesInput(ly.zones, (z) => { ly.zones = z; changed(); }),
        el("button", { class: "ghost danger", "data-icon": "bin", title: t("Quitar capa"), "aria-label": t("Quitar capa"), onclick: () => { sc.layers.splice(li, 1); changed(); renderScenes(); } })),
      grid));
  });
  box.append(el("div", { class: "row" },
    el("button", { "data-icon": "plus", onclick: () => { sc.layers.push({ name: `${t("Capa")} ${sc.layers.length + 1}`, zones: "all", steps: [] }); changed(); renderScenes(); } }, t("Añadir capa")),
    el("button", { onclick: () => (S.loop ? stopLoop() : startLoop(sc)) }, S.loop ? t("Parar") : "▶ " + t("Probar en bucle")),
    el("button", { onclick: async () => {
      const others = S.library.filter((s) => s.id !== sc.id);
      try { await api("scenes", { method: "PUT", body: JSON.stringify({ scenes: [...others, sc] }) }); S.library = [...others, JSON.parse(JSON.stringify(sc))]; status(t("Guardada en la biblioteca")); renderScenes(); }
      catch (err) { status(err.message, true); }
    }, disabled: !S.info.can_save_scenes }, t("Guardar en la biblioteca"))));
  // paso elegido
  if (S.stepSel && sc.layers[S.stepSel.li] && sc.layers[S.stepSel.li].steps.includes(S.stepSel.step)) {
    const st = S.stepSel.step;
    const fxSel = fxOptions(st.fx);
    fxSel.addEventListener("change", () => { st.fx = fxSel.value || null; S.brush = { fx: st.fx, params: { ...st.params } }; changed(); renderScenes(); });
    box.append(el("h3", {}, `${t("Paso")} · ${t("Beat")} ${st.at + 1}`), el("label", { class: "f" }, t("Efecto"), fxSel));
    if (st.fx) box.append(paramsEditor(st.fx, st.params, () => { S.brush = { fx: st.fx, params: { ...st.params } }; changed(); }));
    box.append(el("div", { class: "row" },
      el("button", { onclick: () => st.fx && fire({ fx: st.fx, params: { zones: sc.layers[S.stepSel.li].zones, ...st.params } }) }, t("Probar")),
      el("button", { class: "danger", onclick: () => { const ly = sc.layers[S.stepSel.li]; ly.steps.splice(ly.steps.indexOf(st), 1); S.stepSel = null; changed(); renderScenes(); } }, t("Quitar paso"))));
  }
  return box;
}
function startLoop(sc) {
  if (S.playing) pause();
  const period = 60 / bpm();
  const start = performance.now();
  let last = -1e-9;
  const run = () => {
    if (!S.loop) return;
    const beats = ((performance.now() - start) / 1000) / period, k = Math.floor(beats / sc.length_beats);
    const rel = beats - k * sc.length_beats, prevRel = last - Math.floor(last / sc.length_beats) * sc.length_beats;
    const wrapped = Math.floor(last / sc.length_beats) !== k;
    for (const ly of sc.layers) for (const st of ly.steps) {
      if (!st.fx) continue;
      const hit = wrapped ? (st.at > prevRel || st.at <= rel) : (st.at > prevRel && st.at <= rel);
      if (hit || (last < 0 && st.at === 0)) fire({ fx: st.fx, params: { zones: ly.zones, ...st.params } });
    }
    last = beats;
    S.loop = requestAnimationFrame(run);
  };
  S.loop = requestAnimationFrame(run);
  renderScenes();
}
function stopLoop() { if (S.loop) { cancelAnimationFrame(S.loop); S.loop = null; renderScenes(); } }

function showTab(which) {
  $("#tabEvent").classList.toggle("on", which === "event"); $("#tabScene").classList.toggle("on", which === "scene");
  $("#paneEvent").hidden = which !== "event"; $("#paneScene").hidden = which !== "scene";
}
function changed() { S.timeline = expandTimeline(S.show); setDirty(true); }

// --- temas ---------------------------------------------------------------------------------
function renderTracks() {
  const ul = $("#tracks"); ul.replaceChildren();
  for (const tr of S.tracks) {
    ul.append(el("li", { class: S.track && S.track.id === tr.id ? "on" : "", onclick: () => openTrack(tr) },
      tr.has_show ? el("span", { class: "dot", title: "✓" }) : null,
      el("span", { class: "t" }, `${tr.artist ? tr.artist + " — " : ""}${tr.title}`),
      el("span", { class: "m" }, `${tr.bpm ? Math.round(tr.bpm * 10) / 10 : "–"}${tr.camelot ? " · " + tr.camelot : ""}`)));
  }
}
let searchTimer = null;
$("#search").addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(async () => { S.tracks = await api("tracks?q=" + encodeURIComponent($("#search").value)); renderTracks(); }, 250);
});
async function openTrack(tr) {
  if (S.dirty && !confirm(t("¿Descartar los cambios sin guardar?"))) return;
  pause(); stopLoop();
  status(t("Cargando…"));
  try {
    const [an, show] = await Promise.all([api("analysis/" + encodeURIComponent(tr.id)), api("show/" + encodeURIComponent(tr.id))]);
    S.track = tr; S.analysis = an;
    S.beats = an.beats_ms.map((x) => x / 1000); S.bars = an.bars || "";
    loadShow(show);
    S.sel = null; S.range = null; S.sceneEdit = null; S.stepSel = null;
    fit(); S.pos0 = 0; S.lastBeat = null;
    audioOk = false;
    if (S.info.mode === "local" && tr.has_audio) {
      audio.src = "../api/audio/" + encodeURIComponent(tr.id);
      audio.oncanplay = () => { audioOk = true; };
      audio.onerror = () => { audioOk = false; status(t("Sin audio: la vista previa sigue el BPM del tema")); };
    } else { audio.removeAttribute("src"); status(t("Sin audio: la vista previa sigue el BPM del tema")); }
    $("#trackName").textContent = `${tr.artist ? tr.artist + " — " : ""}${tr.title}`;
    for (const b of ["#btnPlay", "#btnStop", "#btnRegen"]) $(b).disabled = false;
    setDirty(false); renderTracks(); renderEvent(); renderScenes();
  } catch (err) { status(err.message, true); }
}
function loadShow(show) {
  S.show = { title: show.title || "", format_version: show.format_version, track_id: show.track_id,
    events: show.events || [], scenes: show.scenes || [], clips: show.clips || [] };
  S.timeline = expandTimeline(S.show);
}
function fit() { S.view.ppb = Math.max(0.2, (cv.clientWidth - 10) / (nBeats() + 4)); S.view.start = 0; }

async function save() {
  if (!S.show) return;
  try {
    const res = await api("show/" + encodeURIComponent(S.track.id), { method: "PUT", body: JSON.stringify(S.show) });
    loadShow(res); setDirty(false); status(t("Guardado"));
    const tr = S.tracks.find((x) => x.id === S.track.id); if (tr) { tr.has_show = true; renderTracks(); }
  } catch (err) { status(err.message, true); }
}
async function regenerate() {
  if (S.dirty && !confirm(t("¿Descartar los cambios sin guardar?"))) return;
  try {
    const res = await api("show/" + encodeURIComponent(S.track.id) + "/regenerate", { method: "POST" });
    // Se conservan las subescenas, los trozos y los eventos a mano (también los aún sin guardar).
    const keep = { scenes: S.show.scenes, clips: S.show.clips, manual: S.show.events.filter((e) => e.source === "manual") };
    loadShow(res); S.show.scenes = keep.scenes; S.show.clips = keep.clips;
    const beats = new Set(keep.manual.map((e) => e.beat));
    S.show.events = S.show.events.filter((e) => e.source !== "manual" && !beats.has(e.beat)).concat(keep.manual);
    S.timeline = expandTimeline(S.show); S.sel = null; setDirty(true); status(t("Rehecho con el análisis y las reglas (sin guardar)"));
    renderEvent(); renderScenes();
  } catch (err) { status(err.message, true); }
}

// --- arranque ------------------------------------------------------------------------------
async function init() {
  try { S.info = await api("info"); } catch { S.info = { mode: "cloud" }; }
  LANG = (S.info.lang || document.documentElement.lang) === "en" ? "en" : "es";
  document.documentElement.lang = LANG; setLang(LANG);
  for (const n of document.querySelectorAll("[data-t]")) n.textContent = t(n.textContent.trim());
  for (const n of document.querySelectorAll("[data-tp]")) n.placeholder = t(n.placeholder);
  document.title = "Mixlight · " + t("Editor de efectos");
  const [catalog, layout] = await Promise.all([api("catalog").catch(() => null), api("layout").catch(() => null)]);
  const effs = catalog && Array.isArray(catalog.effects) ? catalog.effects
    : Object.entries((catalog && catalog.effects) || catalog || {}).map(([id, params]) => ({ id, params }));
  S.fx = effs.map((f) => ({ id: f.id, name: (f.name && (f.name[LANG] || f.name.es)) || f.id, params: f.params || {}, background: f.background }));
  S.bg = new Set(effs.filter((f) => f.background).map((f) => f.id));
  if (!S.bg.size) ["color", "off", "pulse", "breathe", "alternate", "chase", "wave", "twinkle"].forEach((x) => S.bg.add(x));
  S.layout = fillDefaults((layout && layout.layout ? layout.layout : layout) || {});
  try { if (S.layout) S.stage = createStage($("#stageBox"), S.layout, { view: "3d", editable: false, showBoards: false, labels: false,
    text: { asDj: t("Ver como DJ"), asCrowd: t("Ver como espectador"), exitPov: t("Salir de esta vista") } }); }
  catch (err) { console.error(err); }
  if (S.info.can_send) { $("#liveWrap").hidden = false; $("#toLights").addEventListener("change", (e) => { S.toLights = e.target.checked; }); }
  S.info.can_save_scenes = S.info.mode === "local";
  try { S.tracks = await api("tracks"); } catch { S.tracks = []; }
  try { S.library = (await api("scenes")).scenes || []; } catch { S.library = []; }
  if (!S.tracks.length) {
    const p = $("#noTracks"); p.hidden = false;
    p.textContent = S.info.mode === "local" ? t("No hay temas con análisis de Rekordbox.")
      : t("Aquí se editan los efectos de tus temas con Mixlight abierto en tu PC (Luces → Efectos…). En la web puedes ver la sesión de ejemplo en la vista previa.");
  }
  renderTracks(); renderEvent(); renderScenes();
  $("#btnPlay").addEventListener("click", () => (S.playing ? pause() : play()));
  $("#btnStop").addEventListener("click", () => { pause(); seekBeat(1); });
  $("#btnSave").addEventListener("click", save);
  $("#btnRegen").addEventListener("click", regenerate);
  $("#tabEvent").addEventListener("click", () => { showTab("event"); renderEvent(); });
  $("#tabScene").addEventListener("click", () => { showTab("scene"); renderScenes(); });
  $("#zoomIn").addEventListener("click", () => { S.view.ppb = Math.min(60, S.view.ppb * 1.5); });
  $("#zoomOut").addEventListener("click", () => { S.view.ppb = Math.max(0.2, S.view.ppb / 1.5); });
  $("#zoomFit").addEventListener("click", fit);
  window.addEventListener("keydown", (ev) => {
    if (ev.target.closest("input, select, textarea")) return;
    if (ev.code === "Space") { ev.preventDefault(); S.playing ? pause() : play(); }
    if ((ev.ctrlKey || ev.metaKey) && ev.key === "s") { ev.preventDefault(); save(); }
    if ((ev.key === "Delete" || ev.key === "Backspace") && S.sel && S.sel.type === "event") { S.show.events.splice(S.sel.i, 1); S.sel = null; changed(); renderEvent(); }
  });
  window.addEventListener("beforeunload", (ev) => { if (S.dirty) { ev.preventDefault(); ev.returnValue = ""; } });
  const want = new URLSearchParams(location.search).get("track");
  if (want) { const tr = S.tracks.find((x) => x.id === want); if (tr) openTrack(tr); }
  requestAnimationFrame(tick);
}
S.timeline = [];
init();
