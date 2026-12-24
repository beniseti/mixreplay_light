// Mixlight — vista previa: una sesión grabada (o la de ejemplo de la web) con sus luces en el
// escenario 3D (CLAUDE.md §19). Misma idea que replay.py + engine.py, en el navegador:
// faders, posición y tema de cada deck salen del registro del mezclador (`<sesión>.mix.json`); manda el
// deck que suena con el fader más alto; los efectos son los que se dispararon de verdad en cada tema
// (bloque `lights` → `timeline`, con las subescenas del usuario). Con el audio de la sesión si lo hay.

import { createStage } from "./stage3d.js";
import { EXAMPLE_STAGES, fillDefaults, loadStage, pickedStage } from "./layout.js";
import { setupVideo } from "./preview-video.js";
import { setupLink } from "./preview-share.js";

const $ = (s) => document.querySelector(s);
const EN = {
  "Escenario": "Stage", "Discoteca": "Club", "Club grande": "Big club", "Rave": "Rave", "Habitación": "Bedroom",
  "Ver como DJ": "View as DJ", "Ver como espectador": "View from the crowd", "Salir de esta vista": "Leave this view",
  "Vista previa": "Preview", "Vista desde arriba": "Top view", "Vista 3D": "3D view",
  "No hay sesiones con luces todavía. Graba una sesión con Mixlight instalado y aparecerá aquí.":
    "No sessions with lights yet. Record a session with Mixlight installed and it will show up here.",
  "Todavía no hay sesión de ejemplo.": "There is no example session yet.",
  "Sesión de ejemplo": "Example session", "deck": "deck", "manda": "leads", "parado": "stopped",
  "sin audio": "no audio", "efecto básico": "basic effect", "Cargando…": "Loading…",
  "Intro": "Intro", "Groove": "Groove", "Pico": "Peak", "Breakdown": "Breakdown", "Subida": "Build-up", "Drop": "Drop", "Outro": "Outro",
  "¿Cómo quedaría tu sesión?": "What would your set look like?",
  "Sube una grabación y la ves aquí con sus luces. Gratis, solo necesitas una cuenta.":
    "Upload a recording and watch it here with its lights. Free, all you need is an account.",
  "Subir mi sesión": "Upload my set", "Así queda tu sesión.": "This is your set.",
  "Las luces han salido solas del audio. Con Mixlight siguen lo que pinchas en directo.":
    "The lights came straight from the audio. With Mixlight they follow what you play live.",
  "Son las luces con las que la grabaste. Solo la ves tú y a quien se la compartas.": "These are the lights you recorded it with. Only you and the people you share it with can see it.",
  "Sin música": "No music", "Subir otra": "Upload another", "Configurar el controlador": "Configure the controller",
  "Tu montaje": "Your setup", "Tus escenarios": "Your stages", "Ejemplos": "Examples",
  "Sesión compartida contigo.": "A set shared with you.",
  "Solo para escuchar y ver aquí. No reenvíes el enlace.": "Only to listen to and watch here. Please don't forward the link.",
  "Ver la revisión de la mezcla": "See the mix review", "Este enlace ya no está disponible": "This link is no longer available",
  // vídeo
  "Crear vídeo": "Create video", "Vídeo para tus historias": "Video for your stories", "Tema": "Track", "Tema sin nombre": "Untitled track",
  "Tramo": "Part", "Duración": "Length", "Formato": "Format", "Cámara": "Camera", "Historia": "Story", "Cuadrado": "Square", "Horizontal": "Landscape",
  "Toda la sala": "Whole room", "Desde el público": "From the crowd", "Desde la cabina": "From the booth",
  "Enseñar el nombre del tema": "Show the track name", "Ver el tramo": "Play this part", "Parar": "Stop", "Cancelar": "Cancel", "Cerrar": "Close",
  "Arrastra el recuadro para elegir el tramo. Los drops van en naranja.": "Drag the box to choose the part. Drops are in orange.",
  "Se hace en tu navegador: deja esta pestaña a la vista hasta que acabe.": "It is made in your browser: keep this tab visible until it finishes.",
  "Si la música no es tuya, la red social puede silenciar el vídeo.": "If the music isn't yours, the social network may mute the video.",
  "Acceso a la sesión con sus luces": "Access to the set with its lights", "Crear enlace de acceso": "Create access link",
  "Crea un enlace privado para que quien tú quieras vea la sesión entera, además del vídeo.": "Create a private link so the people you choose can see the whole set as well as the video.",
  "Solo pueden entrar los invitados que has puesto.": "Only the guests you added can get in.",
  "Compartir vídeo": "Share video", "Descargar": "Download", "Hacer otro": "Make another",
  "Para subirlo a una historia desde el ordenador, descárgalo y pásalo al móvil.": "To post it as a story from a computer, download it and send it to your phone.",
  "Parte del tema": "Part of the track", "Un segundo antes": "One second earlier", "Un segundo después": "One second later",
  "Este navegador no puede crear vídeos. Prueba con Chrome o Edge actualizados.": "This browser can't create videos. Try an up-to-date Chrome or Edge.",
  "No se pudo crear el vídeo: {error}": "Could not create the video: {error}",
  "No se pudo compartir. Descárgalo y súbelo tú.": "Could not share it. Download it and post it yourself.",
  "Chorus": "Chorus", "Up": "Up", "Down": "Down", "Bridge": "Bridge",
  // enlace
  "Compartir": "Share", "Compartir la sesión con sus luces": "Share the set with its lights",
  "Es un enlace privado: cada invitado entra con la contraseña y un código que le llega a su correo. Puede ver y escuchar la sesión, no descargarla.":
    "It is a private link: each guest gets in with the password and a code sent to their email. They can watch and listen to the set, not download it.",
  "Correos de los invitados, separados por comas. Como mucho": "Guests' email addresses, separated by commas. At most", "Caduca en": "Expires in",
  "1 día": "1 day", "{n} días": "{n} days",
  "Declaro bajo mi responsabilidad que tengo los derechos o licencias de las pistas de esta sesión y que la comparto solo para una revisión privada, no para difundirla.":
    "I declare under my own responsibility that I hold the rights or licences for the tracks in this session and that I share it only for a private review, not to distribute it.",
  "Crear enlace": "Create link", "Enlace creado. Envía a cada invitado el enlace y la contraseña.": "Link created. Send each guest the link and the password.",
  "La contraseña solo se enseña ahora.": "The password is only shown now.", "Contraseña:": "Password:",
  "Copiar enlace y contraseña": "Copy link and password", "Copiado": "Copied", "Enlace": "Link",
  "Puedes anular el enlace cuando quieras en «Mi cuenta».": "You can cancel the link at any time in “My account”.",
  "Los enlaces privados son de los planes de pago de MixReplay.": "Private links are part of MixReplay's paid plans.", "Ver los planes": "See the plans",
};
let LANG = "es";
const t = (s) => (LANG === "en" && EN[s]) || s;
// Efecto básico mientras manda un tema sin efectos guardados (como `lights.fallback` de la app).
const FALLBACK = { fx: "wave", params: { color: "azul", color2: "morado", beats: 4 } };
const BG = new Set(["color", "off", "pulse", "breathe", "alternate", "chase", "wave", "twinkle", "melody", "kicks"]);

async function api(path) {
  const r = await fetch("../api/" + path, { credentials: "same-origin" });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(d.error || d.detail || r.statusText), { status: r.status });
  return d;
}

// --- datos de la sesión ----------------------------------------------------------------------
const P = { stage: null, data: null, playing: false, pos0: 0, clock0: 0, audioOff: 0, audioOk: false,
  lead: null, leadKey: null, lastBeat: null, lastFx: "" };

function prepare(payload) {
  const { session, mix } = payload;
  const started = Date.parse(mix.started_at || session.started_at);
  const col = Object.fromEntries((mix.columns || []).map((c, i) => [c, i]));
  const rows = [...(mix.samples || [])].sort((a, b) => a[0] - b[0]);
  const decks = mix.decks || 2;
  const tracks = {};
  for (const [path, it] of Object.entries((mix.lights || {}).tracks || {})) {
    const beats = (it.analysis && it.analysis.beats_ms || []).map((x) => x / 1000);
    const sections = sectionsOf(it.analysis);
    tracks[path] = { ...it, beats, sections, timeline: (it.timeline || []).slice().sort((a, b) => a.beat - b.beat) };
  }
  // `initial`: temas que ya estaban en los decks al empezar a grabar (no tienen evento de carga)
  const loads = (mix.initial || []).filter((x) => x.anlz_path)
    .concat((session.tracks || []).filter((x) => x.anlz_path && x.at).map((x) => ({ ...x, t: (Date.parse(x.at) - started) / 1000 })))
    .map((x) => ({ t: x.t, deck: x.deck, path: x.anlz_path, title: x.title, artist: x.artist }))
    .sort((a, b) => a.t - b.t);
  const audio = session.audio || {};
  const audioOff = audio.started_at ? (Date.parse(audio.started_at) - started) / 1000 : 0;
  const duration = Math.max(rows.length ? rows.at(-1)[0] : 0, audio.duration_s ? audio.duration_s + audioOff : 0);
  return { rows, ts: rows.map((r) => r[0]), col, own: !!payload.own, decks, tracks, loads, duration, audioOff, audioLen: audio.duration_s || 0, audio_url: payload.audio_url,
    transitions: (session.transitions || []).map((x) => ({ a: (Date.parse(x.start) - started) / 1000, b: (Date.parse(x.end) - started) / 1000 })) };
}
// Secciones aproximadas para el rótulo: las frases del análisis (la estructura completa la calcula Python).
function sectionsOf(an) {
  if (!an) return [];
  const ph = an.phrases || [];
  return ph.map(([b, label], i) => ({ start: b, end: i + 1 < ph.length ? ph[i + 1][0] : 1e9, label }));
}
function value(row, name) { const i = P.data.col[name]; return i == null || !row ? null : row[i]; }
function idx(ts, t) { let lo = 0, hi = ts.length - 1, r = -1; while (lo <= hi) { const m = (lo + hi) >> 1; if (ts[m] <= t) { r = m; lo = m + 1; } else hi = m - 1; } return r; }
function deckAt(n, t) {
  const D = P.data, k = idx(D.ts, t), row = D.rows[k], nxt = D.rows[k + 1];
  let load = null; for (const l of D.loads) { if (l.t > t) break; if (l.deck === n) load = l; }
  if (!row) return { n, load, fader: 0, playing: false, pos: null };
  const fader = value(row, `d${n}_fader`) || 0, playing = !!value(row, `d${n}_playing`);
  let pos = value(row, `d${n}_pos`);
  if (pos != null) {
    const dt = t - row[0], npos = nxt ? value(nxt, `d${n}_pos`) : null, span = nxt ? nxt[0] - row[0] : 0;
    if (npos != null && span > 0 && npos - pos >= 0 && npos - pos <= span * 1.2 + 0.05) pos += (npos - pos) * dt / span;
    else if (playing) pos += dt;
  }
  return { n, load, fader, playing, pos, bpm: value(row, `d${n}_bpm`),
    low: value(row, `d${n}_low`), high: value(row, `d${n}_high`), mid: value(row, `d${n}_mid`) };
}
function timeBeat(B, sec) {
  if (!B.length) return 1;
  let lo = 0, hi = B.length - 1;
  if (sec <= B[0]) return 1 + (sec - B[0]) / ((B[1] - B[0]) || 0.5);
  while (lo < hi) { const m = (lo + hi + 1) >> 1; if (B[m] <= sec) lo = m; else hi = m - 1; }
  const step = lo + 1 < B.length ? B[lo + 1] - B[lo] : (B[lo] - B[lo - 1]) || 0.5;
  return lo + 1 + (sec - B[lo]) / step;
}
// BPM alrededor de ese beat (una sesión entera cambia de tempo; en un tema suelto da lo mismo)
function bpmAt(B, beat) {
  const i = Math.max(0, Math.min(B.length - 1, Math.round(beat) - 1)), a = Math.max(0, i - 16), b = Math.min(B.length - 1, i + 16);
  return b > a ? 60 * (b - a) / (B[b] - B[a]) : 120;
}
const bpmOf = (B) => (B.length > 1 ? 60 * (B.length - 1) / (B.at(-1) - B[0]) : 120);

// --- reproducción ----------------------------------------------------------------------------
const audio = $("#audio");
function now() {
  if (P.audioOk) return audio.currentTime + P.data.audioOff;
  return P.playing ? P.pos0 + (performance.now() - P.clock0) / 1000 : P.pos0;
}
// `at`: beat en el que se manda, si es más tarde que el del evento (engancharse a mitad)
function command(e, bpm, at) {
  const cmd = { fx: e.fx };
  if (at != null && e.beat != null && BEAT.has(e.fx)) cmd.phase = LEVELS.has(e.fx) ? Math.max(0, at - e.beat) : at - Math.floor(at);
  for (const [k, v] of Object.entries(e.params || {})) cmd[k] = v === "live" ? Math.round(bpm * 10) / 10 : v;
  return cmd;
}
function name(e, cmd, label) {
  if (WEB) P.lastFx = NAMES[e.fx] || e.fx;                  // en la web, solo el nombre del efecto
  else P.lastFx = `${e.fx}${cmd.color ? " · " + cmd.color : ""}${cmd.zones && cmd.zones !== "all" ? " · " + cmd.zones : ""}`;
  if (label) P.lastFx += ` — ${label}`;
}
// Manda el deck que suena con el fader más alto; con los faders iguales, el que tiene más graves,
// luego más agudos y luego más medios (como LeadDeckTracker). Todo igual: el que ya mandaba.
const TIE = 0.02;
function pickLead(decks, prev) {
  const vol = (d) => (d.playing ? d.fader : 0);
  const highest = (list, f) => { const top = Math.max(...list.map(f)); return list.filter((d) => top - f(d) <= TIE + 1e-9); };
  let tied = decks.filter((d) => vol(d) > 0.05);
  if (!tied.length) return null;
  tied = highest(tied, vol);
  for (const band of ["low", "high", "mid"]) {
    if (tied.length > 1 && tied.every((d) => d[band] != null)) tied = highest(tied, (d) => d[band]);
  }
  return tied.find((d) => d.n === prev) || tied[0];
}
// Avanza el estado `T` ({lead, leadKey, lastBeat}) hasta el segundo `s` y manda con `emit(cmd, e, rótulo)` los
// efectos que tocan. Lo usan la página (T = P) y el vídeo, que tiene su propio reloj.
function advance(T, s, playing, emit) {
  const D = P.data, decks = Array.from({ length: D.decks }, (_, i) => deckAt(i + 1, s)), lead = pickLead(decks, T.lead);
  const tr = lead && lead.load ? D.tracks[lead.load.path] : null, key = lead ? `${lead.n}|${lead.load ? lead.load.path : ""}` : null;
  const out = { decks, lead, bpm: lead && lead.bpm || 120, section: "", known: false };
  if (tr && tr.timeline.length && tr.beats.length && lead.pos != null) {
    const b = timeBeat(tr.beats, lead.pos), bpm = D.own ? bpmAt(tr.beats, b) : bpmOf(tr.beats);
    if (key !== T.leadKey || T.lastBeat == null || b < T.lastBeat || b - T.lastBeat > 8) {
      // Cambio de deck/tema o salto: se engancha con el último efecto de fondo (como engine.py).
      const e = tr.timeline.filter((x) => x.beat <= b && BG.has(x.fx)).at(-1) || FALLBACK;
      emit(command(e, bpm, b), e);
    } else if (playing) {
      for (const e of tr.timeline) if (e.beat > T.lastBeat && e.beat <= b) emit(command(e, bpm), e);
      // Cada compás, BPM y fase reales, como hace la app en directo
      if (Math.floor((b - 1) / 4) !== Math.floor((T.lastBeat - 1) / 4)) emit({ fx: "sync", bpm, phase: b - Math.floor(b) });
    }
    T.lastBeat = b;
    const sec = tr.sections.filter((x) => x.start <= b).at(-1);
    Object.assign(out, { bpm, section: sec ? sec.label : "", known: true });
  } else if (lead) {
    // Tema sin efectos en la sesión: el efecto básico al BPM del deck (nunca a oscuras mientras suena).
    const e = { ...FALLBACK, params: { ...FALLBACK.params, bpm: out.bpm } };
    if (T.leadKey !== key) emit(command(e, out.bpm), e, t("efecto básico"));
    T.lastBeat = null;
  } else {
    if (T.leadKey !== key) emit({ fx: "twinkle", color: "#26262B", density: 0.05 });
    T.lastBeat = null;
  }
  T.lead = lead ? lead.n : null; T.leadKey = key;
  return out;
}
// Qué efecto hay en cada momento de la sesión: [{t, fx}], una entrada por cambio (la misma lógica que `step`).
const BEAT = new Set(["pulse", "alternate", "chase", "wave", "twinkle", "melody", "kicks"]), LEVELS = new Set(["melody", "kicks"]);
const CLEARS = new Set(["strobe", "rainbow", "build", "build_light", "prebuild", "follow", "roll", "rise"]);     // al acabar, a oscuras
function effectPlan() {
  const D = P.data, dt = 0.2, raw = [];
  let prev = null, key0, last = null;
  for (let s = 0; s <= D.duration; s += dt) {
    const lead = pickLead(Array.from({ length: D.decks }, (_, i) => deckAt(i + 1, s)), prev);
    const key = lead ? `${lead.n}|${lead.load ? lead.load.path : ""}` : null, tr = lead && lead.load ? D.tracks[lead.load.path] : null;
    if (tr && tr.timeline.length && tr.beats.length && lead.pos != null) {
      const b = timeBeat(tr.beats, lead.pos);
      if (key !== key0 || last == null || b < last || b - last > 8) raw.push({ t: s, e: tr.timeline.filter((e) => e.beat <= b && BG.has(e.fx)).at(-1) || FALLBACK });
      else for (const e of tr.timeline) if (e.beat > last && e.beat <= b) raw.push({ t: s - dt * (b - e.beat) / (b - last), e });
      last = b;
    } else { if (key !== key0) raw.push({ t: s, e: lead ? FALLBACK : null }); last = null; }
    prev = lead ? lead.n : null; key0 = key;
  }
  const plan = [], add = (time, fx) => { if (!plan.length || plan.at(-1).fx !== fx) plan.push({ t: time, fx }); };
  let base = null;
  raw.forEach(({ t: at, e }, i) => {
    const fx = e ? e.fx : null;
    if (!fx || BG.has(fx)) base = fx;
    add(at, fx);
    const ms = fx && !BG.has(fx) ? Number(e.params && e.params.dur_ms) : 0, end = at + ms / 1000;     // temporal: qué queda al acabar
    if (CLEARS.has(fx)) base = "off";
    if (ms > 0 && end + 0.15 < (raw[i + 1] ? raw[i + 1].t : D.duration)) add(end, base);
  });
  return plan;
}
function step() {
  if (!P.data) return;
  const tnow = Math.max(0, Math.min(P.data.duration, now()));
  const { decks, lead, bpm, section, known } = advance(P, tnow, P.playing, (cmd, e, label) => { if (P.stage) P.stage.applyCommand(cmd); if (e) name(e, cmd, label); });
  const l = lead && lead.load;
  $("#nowTrack").textContent = l ? `${l.artist ? l.artist + " — " : ""}${l.title || ""}` : "";
  $("#nowSection").textContent = !lead ? "" : `${known && P.data.own ? "" : `${t("deck")} ${lead.n} · `}${known ? `${section ? t(section) : ""} · ` : ""}${Math.round(bpm)} BPM`;
  $("#nowFx").textContent = P.lastFx;
  $("#clock").textContent = `${Math.floor(tnow / 60)}:${String(Math.floor(tnow % 60)).padStart(2, "0")}`;
  $("#decks").replaceChildren(...(P.data.own ? [] : decks).map((d) => {
    const s = document.createElement("span");
    if (lead && d.n === lead.n) s.className = "lead";
    s.innerHTML = `<b>${t("deck")} ${d.n}</b> ${d.load ? (d.load.title || "").replace(/</g, "&lt;") : "—"} · fader ${Math.round(d.fader * 100)} %${d.playing ? "" : " · " + t("parado")}`;
    return s;
  }));
  drawScrub(tnow);
  if (P.playing && tnow >= P.data.duration) pause();
}
function loop() { if (!P.filming) step(); requestAnimationFrame(loop); }
function play() {
  if (!P.data) return;
  P.playing = true; P.lastBeat = null; P.leadKey = null;
  if (P.audioOk) audio.play().catch(() => { P.audioOk = false; P.clock0 = performance.now(); });
  else P.clock0 = performance.now();
  $("#play").textContent = "❚❚";
}
function pause() {
  if (P.audioOk) audio.pause(); else P.pos0 = now();
  P.playing = false; $("#play").textContent = "▶";
}
function seek(sec) {
  sec = Math.max(0, Math.min(P.data.duration, sec));
  if (P.audioOk) audio.currentTime = Math.max(0, sec - P.data.audioOff);
  P.pos0 = sec; P.clock0 = performance.now(); P.lastBeat = null; P.leadKey = null;
}

// --- barra de la sesión ------------------------------------------------------------------------
const sc = $("#scrubCv"), sctx = sc.getContext("2d");
function drawScrub(tnow) {
  const dpr = devicePixelRatio || 1, w = sc.clientWidth, h = sc.clientHeight;
  if (sc.width !== w * dpr) { sc.width = w * dpr; sc.height = h * dpr; }
  sctx.setTransform(dpr, 0, 0, dpr, 0, 0); sctx.clearRect(0, 0, w, h);
  const D = P.data, X = (s) => (s / (D.duration || 1)) * w;
  D.loads.forEach((l, i) => {
    sctx.fillStyle = i % 2 ? "#26262B" : "#2a1f15";
    const nx = D.loads[i + 1] ? X(D.loads[i + 1].t) : w;
    sctx.fillRect(X(l.t), 0, nx - X(l.t), h);
  });
  if (D.own) for (const { beats: B, sections } of Object.values(D.tracks)) {     // sesión propia: dónde están los drops
    const at = (b) => B[Math.max(0, Math.min(B.length - 1, Math.round(b) - 1))];
    for (const s of sections) {
      const k = { Drop: 1, Pico: 0.75, Groove: 0.45, Subida: 0.6 }[s.label] || 0.25, y = h * (1 - k);
      sctx.fillStyle = s.label === "Drop" ? "#F0632F" : "#4a3a30";
      sctx.fillRect(X(at(s.start)), y, Math.max(1, X(at(s.end)) - X(at(s.start)) - 1), h - y);
    }
  }
  sctx.fillStyle = "rgba(240,99,47,.35)";
  for (const tr of D.transitions) sctx.fillRect(X(tr.a), 0, Math.max(2, X(tr.b) - X(tr.a)), h);
  for (const c of D.plan) {                               // cambios de efecto
    sctx.fillStyle = "rgba(237,237,239,.22)"; sctx.fillRect(Math.round(X(c.t)), 0, 1, h);
    sctx.fillStyle = "rgba(237,237,239,.9)"; sctx.fillRect(Math.round(X(c.t)), h - 9, 1, 9);
  }
  sctx.fillStyle = "#ff3b30"; sctx.fillRect(X(tnow) - 1, 0, 2, h);
}
$("#scrub").addEventListener("click", (ev) => { const r = sc.getBoundingClientRect(); seek(((ev.clientX - r.left) / r.width) * P.data.duration); });

// Al pasar por encima: el minuto y el efecto que hay en ese punto
const tip = $("#scrubTip");
$("#scrub").addEventListener("pointermove", (ev) => {
  if (!P.data) return;
  const r = sc.getBoundingClientRect(), x = Math.max(0, Math.min(r.width, ev.clientX - r.left)), at = x / r.width * P.data.duration;
  const cur = P.data.plan.filter((c) => c.t <= at).at(-1), fx = cur && cur.fx;
  tip.textContent = `${Math.floor(at / 60)}:${String(Math.floor(at % 60)).padStart(2, "0")} · ${fx ? NAMES[fx] || fx : t("Sin música")}`;
  tip.hidden = false;
  const left = r.left - tip.parentElement.getBoundingClientRect().left + x, half = tip.offsetWidth / 2;
  tip.style.left = `${Math.max(half, Math.min(tip.parentElement.clientWidth - half, left))}px`;
});
$("#scrub").addEventListener("pointerleave", () => { tip.hidden = true; });

// --- arranque ----------------------------------------------------------------------------------
async function openSession(id) {
  pause();
  $("#empty").hidden = false; $("#empty").textContent = t("Cargando…");
  const payload = await api(SHARED ? `../../s/${encodeURIComponent(SHARED)}/api/lights` : "session/" + encodeURIComponent(id));
  P.id = id;
  P.data = prepare(payload);
  P.data.plan = effectPlan();
  P.audioOk = false; P.pos0 = 0;
  if (P.data.audio_url) {
    audio.src = P.data.audio_url;
    audio.oncanplay = () => { P.audioOk = true; };
  } else audio.removeAttribute("src");
  $("#empty").hidden = true; $("#play").disabled = false;
  if (WEB) invite(P.data.own, !!payload.mine);
  $("#doVideo").hidden = !!SHARED || !P.stage; $("#doShare").hidden = !(WEB && payload.mine);
  const first = P.data.loads[0]; seek(first ? Math.max(0, first.t) : 0);
}
// En la web: invitar a subir una sesión propia (hace falta cuenta) y, si ya es la suya, al controlador.
// `own`: audio de la prueba «Con tu sesión»; `mine`: sesión grabada con la app y subida a su cuenta
// `SHARED`: enlace privado de otra persona (?enlace=…): solo esa sesión, solo para verla y escucharla
let WEB = false, NAMES = {};
const SHARED = new URLSearchParams(location.search).get("enlace");
function invite(own, mine) {
  $("#invite").hidden = false;
  if (SHARED) {
    $("#inviteTitle").textContent = t("Sesión compartida contigo.");
    $("#inviteText").textContent = t("Solo para escuchar y ver aquí. No reenvíes el enlace.");
    $("#inviteAlt").textContent = t("Ver la revisión de la mezcla"); $("#inviteAlt").href = `../../s/${encodeURIComponent(SHARED)}/`;
    $("#inviteGo").textContent = t("Subir mi sesión");
    return;
  }
  $("#inviteTitle").textContent = t(own || mine ? "Así queda tu sesión." : "¿Cómo quedaría tu sesión?");
  $("#inviteText").textContent = t(mine ? "Son las luces con las que la grabaste. Solo la ves tú y a quien se la compartas." : own ? "Las luces han salido solas del audio. Con Mixlight siguen lo que pinchas en directo."
    : "Sube una grabación y la ves aquí con sus luces. Gratis, solo necesitas una cuenta.");
  const go = $("#inviteGo"), alt = $("#inviteAlt");
  go.textContent = t(own || mine ? "Configurar el controlador" : "Subir mi sesión"); go.href = own || mine ? "../tienda/" : "../prueba/";
  alt.hidden = !own; alt.textContent = t("Subir otra"); alt.href = "../prueba/";
}
async function init() {
  let info = {};
  try { info = await api("info"); } catch { /* sin API: modo nube */ }
  LANG = info.lang === "en" ? "en" : "es"; document.documentElement.lang = LANG;
  for (const n of document.querySelectorAll("[data-t]")) n.textContent = t(n.textContent.trim());
  for (const n of document.querySelectorAll("[data-tl]")) n.setAttribute("aria-label", t(n.dataset.tl));
  const demo = info.mode !== "local";
  WEB = demo;
  if (demo) invite(false);
  api("catalog").then((c) => { for (const e of c.effects) NAMES[e.id] = e.name[LANG] || e.name.es; }).catch(() => {});
  // En el PC, tu montaje; en la web, el de ejemplo elegido o uno guardado (?stage=<id>)
  const example = (id) => EXAMPLE_STAGES.some(([k]) => k === id), asked = new URLSearchParams(location.search).get("stage");
  const getStage = async (id) => (id === "mio" ? api("layout") : example(id) ? loadStage(id) : fillDefaults((await api("stages/" + encodeURIComponent(id))).layout));
  let first = demo ? pickedStage() : "mio", layout = null;
  if (demo && asked && !example(asked)) { layout = await getStage(asked).catch(() => null); if (layout) first = asked; }
  if (!layout) layout = await getStage(first).catch(() => null);
  const lay = fillDefaults((layout && layout.layout ? layout.layout : layout) || {});
  if (lay) P.stage = createStage($("#stage"), lay, { view: "3d", editable: false, showBoards: false, labels: false,
    text: { asDj: t("Ver como DJ"), asCrowd: t("Ver como espectador"), exitPov: t("Salir de esta vista") } });
  if (P.stage) {                                          // los escenarios de ejemplo y los tuyos
    const pick = $("#stages"), group = (label, list) => { const g = document.createElement("optgroup"); g.label = label; g.append(...list.map(([id, n]) => new Option(n, id))); return g; };
    pick.hidden = false; pick.setAttribute("aria-label", t("Escenario"));
    if (!demo) pick.append(new Option(t("Tu montaje"), "mio"));
    const saved = demo && !SHARED ? (await api("stages").catch(() => ({}))).stages || [] : [];
    if (demo && !example(first) && !saved.some((x) => x.id === first)) saved.push({ id: first, name: t("Escenario") });
    if (saved.length) pick.append(group(t("Tus escenarios"), saved.map((x) => [x.id, x.name || t("Escenario")])));
    const examples = EXAMPLE_STAGES.map(([id, n]) => [id, t(n)]);
    if (saved.length) pick.append(group(t("Ejemplos"), examples)); else pick.append(...examples.map(([id, n]) => new Option(n, id)));
    pick.value = first;
    pick.addEventListener("change", async () => {
      const id = pick.value, next = await getStage(id).then((x) => fillDefaults(x.layout || x)).catch(() => null);
      if (!next || pick.value !== id) return;
      P.stage.setPov(null); P.stage.setLayout(next); P.stage.fit();
      P.leadKey = undefined; P.lastBeat = null;           // vuelve a poner el efecto que toca
    });
  }
  let view = "3d";
  $("#view").addEventListener("click", () => { view = view === "3d" ? "top" : "3d"; P.stage && P.stage.setView(view); $("#view").textContent = t(view === "3d" ? "Vista desde arriba" : "Vista 3D"); });
  const link = setupLink({ t, session: () => P.id, stage: () => $("#stages").value });
  const video = setupVideo({ P, t, link, canLink: () => !$("#doShare").hidden, stage: () => P.stage, advance, seek, play, pause, now, web: WEB, stages: $("#stages"),
    reset: () => { P.leadKey = undefined; P.lastBeat = null; } });
  $("#doVideo").addEventListener("click", video);
  $("#doShare").addEventListener("click", () => { pause(); link.open(); });
  const list = SHARED ? [{ id: "shared" }] : await api("sessions").catch(() => []);
  const sel = $("#sessions");
  for (const s of list) {
    const o = document.createElement("option"); o.value = s.id;
    o.textContent = s.id === "demo" ? t("Sesión de ejemplo") : s.own ? s.title : `${s.title} · ${(s.started_at || "").slice(0, 16).replace("T", " ")}${s.has_audio ? "" : " · " + t("sin audio")}`;
    sel.append(o);
  }
  sel.addEventListener("change", () => openSession(sel.value));
  $("#play").addEventListener("click", () => (P.playing ? pause() : play()));
  window.addEventListener("keydown", (ev) => { if (ev.code === "Space" && P.data && !document.querySelector("dialog[open]")) { ev.preventDefault(); P.playing ? pause() : play(); } });
  if (!list.length) {
    $("#empty").hidden = false;
    $("#empty").textContent = info.mode === "local" ? t("No hay sesiones con luces todavía. Graba una sesión con Mixlight instalado y aparecerá aquí.")
      : t("Todavía no hay sesión de ejemplo.");
    sel.hidden = true;
  } else {
    const want = new URLSearchParams(location.search).get("session");
    if (SHARED) sel.hidden = true;
    try { await openSession(list.some((s) => s.id === want) ? want : list[0].id); }
    catch (e) {
      if (!SHARED) throw e;
      // Aún no ha entrado con la contraseña y el código: a la puerta del enlace, que lo devuelve aquí
      if (e.status === 403) { location.replace(`../../s/${encodeURIComponent(SHARED)}/?luces=1${asked ? "&stage=" + encodeURIComponent(asked) : ""}`); return; }
      $("#empty").textContent = e.status === 410 || e.status === 404 ? t("Este enlace ya no está disponible") : e.message;
    }
  }
  requestAnimationFrame(loop);
}
init();
