// Mixlight — renderizador común de efectos (sin dibujo).
//
// Aplica los comandos de luces (los mismos JSON que recibe el ESP32 por UDP, docs/luces/protocolo_luces.md)
// y calcula el color de cada LED. Lo usan el simulador (simulator.html) y la escena 3D (stage3d.js),
// así las dos ven exactamente lo mismo que las tiras de verdad. Misma lógica que el firmware
// (esp32/rkbx_lights/src/lights_core.cpp) y misma geometría que layout.py (shape_local).
//
// Uso:
//   import { LightFx, commandFromConfig } from "./fx.js";
//   const fx = new LightFx();
//   fx.setLayout(cmd.strips, cmd.aspect);          // formato del comando «layout»
//   fx.apply({fx: "wave", color: "azul", bpm: 120});
//   fx.forEachLed(performance.now(), (strip, led, zone, rgb) => { … });
//
// Unidades: como el comando «layout», todo va en «anchos de sala» (x 0..1, y 0..aspect, len y z en
// fracción del ancho). Para pasar a metros, multiplicar por el ancho de la sala.

// --- Colores (nombres en español e inglés, o #rrggbb / [r,g,b]) -----------------------------
export const NAMED = {
  rojo: [255, 0, 0], red: [255, 0, 0], verde: [0, 255, 0], green: [0, 255, 0], azul: [0, 80, 255], blue: [0, 80, 255],
  blanco: [255, 255, 255], white: [255, 255, 255], amarillo: [255, 220, 0], yellow: [255, 220, 0],
  naranja: [255, 120, 0], orange: [255, 120, 0], morado: [150, 0, 255], purple: [150, 0, 255],
  violeta: [150, 0, 255], rosa: [255, 60, 160], pink: [255, 60, 160], cian: [0, 230, 255], cyan: [0, 230, 255],
  magenta: [255, 0, 255], negro: [0, 0, 0], black: [0, 0, 0],
};
// Colores de las partes (zonas) en «Mis tiras», el escenario y el efecto «identify» del ESP32.
export const PART_COLORS = ["#ff5c5c", "#ffa94d", "#ffd43b", "#69db7c", "#38d9a9", "#4dabf7", "#748ffc", "#da77f2"];
const PART_RGB = PART_COLORS.map(h => [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)]);
export const partColor = (zone) => PART_COLORS[(zone - 1) % PART_COLORS.length];

export function parseColor(c, dflt) {
  if (Array.isArray(c) && c.length >= 3) return c.slice(0, 3).map(Number);
  if (typeof c === "string") {
    const k = c.trim().toLowerCase();
    if (NAMED[k]) return NAMED[k];
    const m = /^#?([0-9a-f]{6})$/i.exec(k);
    if (m) { const n = parseInt(m[1], 16); return [n >> 16 & 255, n >> 8 & 255, n & 255]; }
  }
  return dflt;
}
export const mix = (a, b, k) => a.map((v, i) => v + (b[i] - v) * k);
export const scale = (a, k) => a.map(v => v * k);
export function hsv(h, s, v) {
  const i = Math.floor(h * 6), f = h * 6 - i, p = v * (1 - s), q = v * (1 - f * s), t = v * (1 - (1 - f) * s);
  const r = [[v, t, p], [q, v, p], [p, v, t], [p, q, v], [t, p, v], [v, p, q]][((i % 6) + 6) % 6];
  return r.map(x => x * 255);
}
// Pseudoaleatorio estable por LED (para los destellos).
// Efectos que siguen el tema (`levels`, ver docs/luces/protocolo_luces.md): el dibujo llega en el comando y aquí solo
// se toca con el reloj de beats. Mismas cuentas que lights_core.cpp. `x` = beats desde el principio.
const digits = (t) => t === "track" ? [] : typeof t === "string" || typeof t === "number" ? [...String(t)].map((c) => parseInt(c, 16)).filter((v) => v >= 0) : [];
export function melodyLevel(lv, x) {                 // 4 niveles por beat, unidos con una línea; sin dibujo, sube y baja
  if (!lv.length) return 0.5 - 0.5 * Math.cos(2 * Math.PI * x / 4);
  const p = Math.max(0, x * 4 - 0.5), i = Math.floor(p), f = p - i, n = lv.length;
  return (lv[i % n] * (1 - f) + lv[(i + 1) % n] * f) / 15;
}
export function kickLevel(lv, x) {                   // [brillo, ¿golpe fuera del beat?]: el último golpe, que se apaga
  if (!lv.length) lv = [15, 0, 0, 0];
  const p = Math.max(0, x * 4), i = Math.floor(p), n = lv.length;
  for (let k = 0; k < 4 && k <= i; k++) {
    const v = lv[(i - k) % n];
    if (v) { const d = Math.max(0, 1 - (p - i + k) / 3.2); return [v / 15 * d * d, (i - k) % 4 !== 0]; }
  }
  return [0, false];
}
export function rollStroke(lv, x, total) {           // [brillo, nº de golpe]; sin dibujo, acelera de 1 a 8 por beat
  const b = Math.floor(x), p = total > 0 ? x / total : 0;
  const r = lv.length ? lv[Math.min(b, lv.length - 1)] : p < 0.4 ? 1 : p < 0.7 ? 2 : p < 0.9 ? 4 : 8;
  if (!r) return [0, 0];
  const s = (x - b) * r, k = Math.floor(s), d = 1 - (s - k);
  return [d * Math.sqrt(d), b * 16 + k];
}
function rollLight(o, now, k) {                      // en cada golpe, trozos de 2 luces al azar: cada vez más y más fuertes
  const bm = 60000 / (o.bpm || 128), [v, n] = rollStroke(o.levels, (now - o.start) / bm, o.dur / bm), p = (now - o.start) / o.dur;
  return hash(Math.floor(k / 2) * 3.7 + n * 1.91) < 0.5 + 0.5 * p ? v * (0.55 + 0.45 * p) : 0;
}
// Subida que se cierra hacia el centro (`rise`): [cuánto está encendido (0..1), brillo (0..1)]. El avance nunca
// retrocede (un paso en cada beat) y lo que suena lo empuja un poco más allá. `d`: 0 = punta de la tira, 1 = centro.
export function riseLevel(lv, x) {                   // sube de golpe y baja con una línea; sin dibujo, late en cada beat
  if (!lv.length) lv = [12, 6, 3, 1];
  const p = Math.max(0, x * 4), i = Math.floor(p), n = lv.length, a = lv[i % n], b = lv[(i + 1) % n];
  return (a - (b < a ? (a - b) * (p - i) : 0)) / 15;
}
export function riseLight(lv, x, beats, from, to, floor, d) {
  const cur = Math.floor(x), v = riseLevel(lv, x), step = (k) => from + (to - from) * Math.min(1, Math.max(0, k) / beats);
  const done = step(cur + Math.min(1, (x - cur) * 4)), reach = done + 0.45 * v * (1 - done);
  const k = Math.max(0, Math.min(1, (reach * 1.1 - d) / 0.1));
  const fresh = d > step(cur) ? (1 - x + cur) ** 2 : 0;                // lo que se enciende en este beat, con chispazo
  const lo = floor + 0.35 * done * (1 - floor);                        // cuanto más cerrada, menos se apaga entre golpes
  return [k * (lo + (1 - lo) * v) * (0.45 + 0.55 * done), 0.6 * fresh];
}
function riseColor(o, now, t) {
  const bm = 60000 / (o.bpm || 128), x = (now - o.start) / bm, beats = Math.max(1, o.dur / bm);
  const [l, w] = riseLight(o.levels, x, beats, o.from, o.to, o.floor, 1 - Math.abs(2 * t - 1));
  return scale(mix(mix(o.color, o.color2, Math.min(1, x / beats)), [255, 255, 255], w), l);
}
function hash(x) { x = Math.sin(x * 12.9898) * 43758.5453; return x - Math.floor(x); }

export const SHAPES = ["line", "arc", "circle", "corner", "rect", "vline", "zigzag", "text"];   // text: para los efectos, una recta

// --- Geometría (misma que layout.py shape_local / shape_height y el firmware shapeLocal) -------
// g: tira en formato del comando (len, gap, segments, rev, shape, bend, split, ratio, z). Punto t
// (0..1 del recorrido desde la entrada de datos, cables entre partes incluidos: ver ledT) relativo
// al centro de la tira, sin girar, en las unidades de g.len.
// Cable entre partes (pedido del usuario): g.len = largo con luces; g.gap = cable entre dos partes.
export const pathLen = (g) => g.len + (Number(g.gap) || 0) * Math.max(0, (Number(g.segments) || 1) - 1);
export const segBounds = (g, c) => [Math.floor(c * g.leds / g.segments), Math.floor((c + 1) * g.leds / g.segments)];
// Píxel p (0..leds, admite fracción) → t del recorrido (igual que layout.py led_t y Engine::pixelT).
export function ledT(g, p) {
  const n = Math.max(1, Number(g.leds) || 1), segs = Math.max(1, Number(g.segments) || 1), gap = Number(g.gap) || 0;
  if (gap <= 0 || segs <= 1) return p / n;
  const i = Math.max(0, Math.min(n - 1, Math.floor(p)));
  let c = 0;
  while (c + 1 < segs && Math.floor((c + 1) * n / segs) <= i) c++;
  const total = pathLen(g);
  return total > 0 ? (p / n * g.len + c * gap) / total : p / n;
}
// Zigzag: piezas de 15 cm con dos curvas de 45° (como layout.py). g.mods = cuántas; sin él, g.len va en metros.
export const ZIGZAG_CM = 15, ZIGZAG_RUN = Math.PI / (2 * Math.SQRT2);
export const zigzagPieces = (meters) => Math.max(1, Math.round(meters * 100 / ZIGZAG_CM));
export function shapeLocal(g, t) {
  if (g.rev) t = 1 - t;
  t = Math.max(0, Math.min(1, t));
  const L0 = pathLen(g);
  if (g.shape === "vline") return [0, 0];             // vertical: un punto visto desde arriba
  if (g.shape === "arc" || g.shape === "circle") {
    const deg = g.shape === "circle" ? 360 : Math.min(360, Math.abs(g.bend));
    if (deg < 1) return [(t - 0.5) * L0, 0];
    const th = deg * Math.PI / 180, r = L0 / th, ph = (t - 0.5) * th;
    const sg = g.shape === "arc" && g.bend < 0 ? -1 : 1;
    return [r * Math.sin(ph), sg * (r * (1 + Math.cos(th / 2)) / 2 - r * Math.cos(ph))];
  }
  if (g.shape === "corner") {
    const sp = Math.max(0.05, Math.min(0.95, g.split)), be = g.bend * Math.PI / 180;
    const cb = Math.cos(be), sb = Math.sin(be);
    const cu = sp * L0 + (1 - sp) * L0 * cb, cv = (1 - sp) * L0 * sb;
    const mu = (Math.min(0, cu) + Math.max(sp * L0, cu)) / 2, mv = (Math.min(0, cv) + Math.max(0, cv)) / 2;
    const [u, v] = t <= sp ? [t * L0, 0] : [sp * L0 + (t - sp) * L0 * cb, (t - sp) * L0 * sb];
    return [u - mu, v - mv];
  }
  if (g.shape === "rect") {
    const k = Math.max(0.1, Math.min(10, g.ratio));
    const w = L0 * k / (2 * (k + 1)), h = L0 / (2 * (k + 1)), d = t * L0;
    if (d <= w) return [-w / 2 + d, -h / 2];
    if (d <= w + h) return [w / 2, -h / 2 + (d - w)];
    if (d <= 2 * w + h) return [w / 2 - (d - w - h), h / 2];
    return [-w / 2, h / 2 - (d - 2 * w - h)];
  }
  if (g.shape === "zigzag") {
    const n = g.mods || zigzagPieces(g.len), k = Math.min(n - 1, Math.floor(t * n)), q = t * n - k;
    const r = Math.SQRT1_2, hh = Math.tan(Math.PI / 8), a = (q <= 0.5 ? q : 1 - q) * Math.PI / 2;
    const x = r * Math.sin(a), y = r * (1 - Math.cos(a)), up = q <= 0.5 ? y : hh - y, c = L0 / n;
    return [(k + (q <= 0.5 ? x : 1 - x)) * c - L0 / 2, ((k % 2 ? hh - up : up) - hh / 2) * c * (g.bend < 0 ? -1 : 1)];
  }
  return [(t - 0.5) * L0, 0];
}
// Altura sobre `z` del punto t: solo la vline sube (al revés, el cable entra por arriba).
export function shapeHeight(g, t) {
  if (g.shape !== "vline") return 0;
  if (g.rev) t = 1 - t;
  return Math.max(0, Math.min(1, t)) * pathLen(g);
}

// Tira del comando «layout» con valores por defecto (igual que el simulador de siempre).
export function normStrip(s, i, n) {
  const num = (v, d) => (v === undefined || v === null || v === "" || isNaN(Number(v))) ? d : Number(v);
  const leds = Math.max(1, Math.min(1000, Number(s.leds ?? s.pixels) || 14));
  const len = s.len !== undefined ? num(s.len, 0.6) : (s.length_cm ? Number(s.length_cm) / 100 / 4 : 0.6);
  const gap = Math.max(0, s.gap !== undefined ? num(s.gap, 0) : (s.gap_cm ? Number(s.gap_cm) / 100 / 4 : 0));
  return {
    leds, segments: Math.max(1, Math.min(8, Number(s.segments) || 1)), gap,
    x: num(s.x, 0.5), y: num(s.y, (i + 1) / (n + 1)), z: Math.max(0, num(s.z, 0)),
    angle: num(s.angle, 0), len, rev: !!(s.rev ?? s.reverse),
    shape: SHAPES.includes(s.shape) ? s.shape : "line",
    bend: num(s.bend, s.shape === "corner" ? 90 : 180), split: num(s.split, 0.5), ratio: num(s.ratio, 2),
    board: Math.max(0, num(s.board ?? s.controller, 0)),   // placa (para chase/alternate por placa)
    ...(s.shape === "zigzag" ? { mods: num(s.mods, 0) } : {}),
    upright: !!s.upright,                                  // solo web: forma de pie (círculo en la pared)
  };
}

// `lights.layout` (formato de config.json, en metros) → parámetros del comando «layout» (en anchos
// de sala), como layout.py layout_command. Así la web dibuja y anima con lo mismo que el ESP32.
export const CM_PER_LED = 5;
export function stageSize(cfg) {
  const st = (cfg && cfg.stage) || {};
  return [Math.max(0.5, Number(st.width_m) || 4), Math.max(0.5, Number(st.depth_m) || 3)];
}
export function commandFromConfig(cfg) {
  const [w, d] = stageSize(cfg);
  const raw = Array.isArray(cfg && cfg.strips) ? cfg.strips : [];
  const strips = raw.map((s, i) => {
    const lengthM = (Number(s.length_cm) > 0 ? Number(s.length_cm) : (Number(s.leds) || 14) * CM_PER_LED) / 100;
    const shape = SHAPES.includes(s.shape) ? s.shape : "line";
    const out = {
      leds: s.leds, segments: s.segments, pin: s.pin,
      x: s.x ?? 0.5, y: s.y ?? (i + 1) / (raw.length + 1), angle: s.angle || 0,
      len: lengthM / w, rev: !!s.reverse, shape,
      bend: s.bend ?? (shape === "corner" ? 90 : 180), split: s.split ?? 0.5, ratio: s.ratio ?? 2,
      z: (Number(s.z) || 0) / w, board: Number(s.controller) || 0,
    };
    if (s.upright) out.upright = true;
    if (shape === "zigzag") out.mods = zigzagPieces(lengthM);
    if (Number(s.gap_cm) > 0 && Number(s.segments) > 1) out.gap = Number(s.gap_cm) / 100 / w;
    return out;
  });
  return { strips, aspect: d / w };
}

// Efectos de fondo: se quedan puestos hasta el siguiente.
const BACKGROUND = new Set(["color", "off", "pulse", "breathe", "alternate", "chase", "wave", "twinkle", "jump", "melody", "kicks"]);

// x en ‰ → orden de izquierda a derecha (persecución), como el ESP32.
export class LightFx {
  constructor() {
    this.strips = [0, 1, 2].map((i) => normStrip({ leds: 14, segments: 1 }, i, 3));
    this.aspect = 0.75;
    this.objects = [];
    this.owner = [];       // una entrada por zona: {strip, seg, a, n, leds, k0, cx}
    this.total = 0;        // píxeles de todas las tiras
    this.zones = [];       // estado de cada zona
    this.brightness = 1;   // 0..1 (ya con la curva del ESP32)
    this.flash = 1;        // intensidad de los destellos (flash, strobe), nunca por debajo de la general
    this.syncs = 0;
    this.recovered = 0;    // efectos que no llegaron y puso un `sync`
    this.lastFx = "";
    this.setLayout(this.strips, this.aspect);
  }

  get zoneCount() { return this.owner.length; }

  // strips/aspect en el formato del comando «layout»; objects (cabina, altavoces) solo para dibujo.
  setLayout(strips, aspect, objects) {
    if (Array.isArray(objects)) this.objects = objects.filter(o => o && (o.kind === "booth" || o.kind === "speaker"));
    const raw = (Array.isArray(strips) ? strips : []).slice(0, 256);      // MAX_TOTAL_STRIPS de layout.js
    const ok = raw.map((s, i) => normStrip(s, i, raw.length));
    if (ok.length || (Array.isArray(strips) && !strips.length)) this.strips = ok;      // [] = sala vacía (web)
    if (aspect && Number(aspect) > 0) this.aspect = Number(aspect);
    this.owner = []; this.total = 0;
    this.strips.forEach((s, si) => {
      for (let c = 0; c < s.segments; c++) {
        const a = Math.floor(c * s.leds / s.segments), b = Math.floor((c + 1) * s.leds / s.segments);
        this.owner.push({ strip: si, seg: c, a, n: b - a, leds: s.leds, k0: this.total + a,
                          cx: this.stageX(si, ledT(s, (a + b) / 2)) });
      }
      this.total += s.leds;
    });
    this.resetZones();
  }

  resetZones() {
    this.zones = Array.from({ length: this.zoneCount }, () => ({
      base: { mode: "solid", color: [0, 0, 0], since: 0 }, prevBase: null, baseAt: 0, overlay: null }));
  }

  // Punto de la luz en la sala: [x, y] en anchos (y: 0..aspect) y altura en anchos.
  stagePoint(si, t) {
    const g = this.strips[si], [u, w] = shapeLocal(g, t), v = g.upright ? 0 : w, r = g.angle * Math.PI / 180;
    return [g.x + Math.cos(r) * u - Math.sin(r) * v, g.y * this.aspect + Math.sin(r) * u + Math.cos(r) * v];
  }
  stageHeight(si, t) { const g = this.strips[si]; return g.z + (g.upright ? shapeLocal(g, t)[1] : shapeHeight(g, t)); }
  stageX(si, t) { return Math.max(0, Math.min(1, this.stagePoint(si, t)[0])); }

  expandZones(spec) {
    const n = this.zoneCount, all = Array.from({ length: n }, (_, i) => i + 1);
    if (spec === undefined || spec === null || spec === "" || spec === "all" || spec === "todas") return all;
    if (Array.isArray(spec)) return spec.map(Number).filter(z => z >= 1 && z <= n);
    const t = String(spec).trim().toLowerCase();
    if (t === "odd" || t === "impares") return all.filter(z => z % 2 === 1);
    if (t === "even" || t === "pares") return all.filter(z => z % 2 === 0);
    const m = /^(strip|tira|section|seccion|sección|segment|segmento):(\d+)$/.exec(t);
    if (m) {
      const k = Number(m[2]);
      return ["strip", "tira"].includes(m[1]) ? all.filter(z => this.owner[z - 1].strip + 1 === k)
                                              : all.filter(z => this.owner[z - 1].seg + 1 === k);
    }
    return t.split(",").map(Number).filter(z => z >= 1 && z <= n);
  }

  // Aplica un comando. Devuelve la lista de zonas afectadas (o null si no es un efecto de zonas).
  // `only` (interno): conjunto de zonas en las que se pone, para repetir uno que no llegó.
  apply(cmd, now0 = performance.now(), only = null) {
    const fx = String(cmd.fx || "?").toLowerCase();
    this.lastFx = fx;
    if (fx === "sync") { this.applySync(cmd, now0); this.applyMissing(cmd, now0); return null; }
    if (fx === "layout") { this.setLayout(cmd.strips, cmd.aspect); return null; }
    if (fx === "hello" || fx === "mic" || fx === "microfono") return null;   // órdenes para la placa
    if (fx === "brightness" || fx === "brillo") {            // intensidad máxima (misma curva que el ESP32)
      const curve = (v) => { const p = Math.max(0, Math.min(100, Number(v))) / 100; return p * p; };
      this.brightness = curve(cmd.level ?? cmd.value ?? 100);
      if (cmd.flash !== undefined) this.flash = curve(cmd.flash);   // destellos (flash, strobe)
      return null;
    }
    // `phase`: punto del beat (0..1) en el que se aplica; se alinea el reloj de beats del efecto.
    const beatMsCmd = 60000 / (Number(cmd.bpm) || 128);
    const now = cmd.phase !== undefined ? now0 - Number(cmd.phase) * beatMsCmd : now0;
    const dur = Number(cmd.dur_ms ?? cmd.duration_ms ?? 0);
    const color = (d) => parseColor(cmd.color, d);
    const targets = this.expandZones(cmd.zones);
    // flash / strobe: intensidad propia (%), por encima de la general (como el ESP32)
    const boost = cmd.boost !== undefined ? Math.pow(Math.max(0, Math.min(100, Number(cmd.boost))) / 100, 2) : null;
    const bpm = Number(cmd.bpm) || 128;
    // Orden de la persecución: de izquierda a derecha en la sala (igual que el ESP32).
    // `scope` (chase): room = toda la sala, board = tiras de la misma placa, strip = dentro de cada tira
    // (en círculos y arcos, órbita luz a luz). Igual que el ESP32 (decisión del usuario, 20 dic 2026).
    const scope = cmd.scope === "board" || cmd.scope === "strip" ? cmd.scope : "room";
    const group = (z) => { const o = this.owner[z - 1]; return scope === "strip" ? "s" + o.strip
                           : scope === "board" ? "b" + this.strips[o.strip].board : "all"; };
    const groups = new Map();
    targets.forEach((z) => { const g = group(z); if (!groups.has(g)) groups.set(g, []); groups.get(g).push(z); });
    const rank = new Map(), gsize = new Map();
    for (const list of groups.values()) {
      const sorted = scope === "strip" ? [...list].sort((p, q) => p - q)
        : [...list].sort((p, q) => (this.owner[p - 1].cx - this.owner[q - 1].cx) || (p - q));
      sorted.forEach((z, i) => { rank.set(z, i); gsize.set(z, list.length); });
    }
    const split = cmd.split === "board" || cmd.split === "room" ? cmd.split : "zones";
    const pct = (v) => v === undefined || v === null || v === "" || isNaN(Number(v)) ? -1 : Number(v);
    // `floor` (0..1): brillo de la parte «apagada» de los efectos rítmicos (sin indicar: el de siempre).
    const floor = cmd.floor === undefined || cmd.floor === null || isNaN(Number(cmd.floor)) ? -1
                  : Math.max(0, Math.min(1, Number(cmd.floor)));
    targets.forEach((z) => {
      const pos = rank.get(z);
      const st = this.zones[z - 1];
      if (only && !only.has(z)) return;
      const setBase = (b) => { st.prevBase = st.base; st.base = { ...b, floor, since: now }; st.baseAt = now; st.overlay = null;
                               if (cmd.n) st.n = Number(cmd.n) >>> 0; };
      const over = (o) => { st.overlay = { ...o, start: now, pos, count: targets.length }; };
      // Strobe, subidas y arcoíris ocupan las luces: se apaga el fondo anterior (como el ESP32).
      const clearBase = () => setBase({ mode: "solid", color: [0, 0, 0] });
      switch (fx) {
        case "color": setBase({ mode: "solid", color: color([0, 80, 255]) }); break;
        case "off": setBase({ mode: "solid", color: [0, 0, 0] }); break;
        case "pulse": setBase({ mode: "pulse", color: color([150, 0, 255]), bpm, stripsPct: pct(cmd.strips_pct) }); break;
        case "breathe": setBase({ mode: "breathe", color: color([0, 80, 255]), period: Number(cmd.period_ms) || 4000 }); break;
        case "alternate": setBase({ mode: "alternate", color: color([150, 0, 255]),
                                    color2: parseColor(cmd.color2, [0, 0, 0]), bpm, zone: z, half: this.half(z, split) }); break;
        case "chase": { const g = this.strips[this.owner[z - 1].strip];
          setBase({ mode: "chase", color: color([255, 120, 0]), bpm, beats: Number(cmd.beats) || 1,
                    pos, count: gsize.get(z) || targets.length,
                    orbit: scope === "strip" && (g.shape === "circle" || g.shape === "arc") }); break; }
        case "wave": setBase({ mode: "wave", color: color([0, 80, 255]), color2: parseColor(cmd.color2, [0, 0, 0]),
                               bpm, beats: Number(cmd.beats) || 4 }); break;
        case "twinkle": setBase({ mode: "twinkle", color: color([0, 80, 255]), color2: parseColor(cmd.color2, [0, 0, 0]),
                                  bpm, density: Number(cmd.density) || 0.15, maxPct: pct(cmd.max_pct) }); break;
        case "jump": setBase({ mode: "jump", color: color([0, 200, 255]), color2: parseColor(cmd.color2, [0, 0, 0]), bpm,
                               left: cmd.left != null ? Number(cmd.left) : 3, right: cmd.right != null ? Number(cmd.right) : 4,
                               size: Math.max(1, Number(cmd.size) || 2), space: cmd.space != null ? Number(cmd.space) : 4 }); break;
        case "melody": setBase({ mode: "melody", color: color([0, 80, 255]), color2: parseColor(cmd.color2, color([0, 80, 255])),
                                 bpm, levels: digits(cmd.levels) }); break;
        case "kicks": setBase({ mode: "kicks", color: color([150, 0, 255]), color2: parseColor(cmd.color2, color([150, 0, 255])),
                                bpm, levels: digits(cmd.levels) }); break;
        case "roll": clearBase(); over({ fx, dur: dur || 8 * 60000 / bpm, color: color([255, 255, 255]), bpm, boost,
                                         levels: digits(cmd.levels) }); break;
        case "rise": { const lv = digits(cmd.levels), c = color([0, 80, 255]);       // con dibujo, dura lo que él
          clearBase(); over({ fx, dur: lv.length >= 4 ? lv.length / 4 * 60000 / bpm : dur || 8000, color: c,
                              color2: parseColor(cmd.color2, c), bpm, levels: lv, floor: floor >= 0 ? floor : 0.2,
                              from: Math.max(0, Math.min(100, pct(cmd.start_pct))) / 100,
                              to: pct(cmd.end_pct) >= 0 ? Math.min(100, Number(cmd.end_pct)) / 100 : 1 }); break; }
        case "flash": over({ fx, dur: dur || 200, color: color([255, 255, 255]), boost }); break;
        case "strobe": clearBase(); over({ fx, dur: dur || 1000, color: color([255, 255, 255]), hz: Number(cmd.hz || 12), boost }); break;
        case "rainbow": clearBase(); over({ fx, dur: dur || 4000, speed: Number(cmd.speed || 0.5) }); break;
        case "build": clearBase(); over({ fx, dur: dur || 8000, color: color([255, 255, 255]), bpm }); break;
        case "build_light": case "buildlight": clearBase(); over({ fx: "build_light", dur: dur || 8000, color: color([0, 80, 255]), bpm }); break;
        case "prebuild": clearBase(); over({ fx, dur: dur || 16000, color: color([0, 80, 255]) }); break;
        case "follow": clearBase(); over({ fx, dur: dur || 4 * 60000 / bpm, color: color([255, 255, 255]), bpm,
                                           beats: Number(cmd.beats) || 2, endBeats: Number(cmd.end_beats) || 0.5,
                                           accelBeats: pct(cmd.accel_beats) >= 0 ? Number(cmd.accel_beats) : 2,
                                           strobeBeats: pct(cmd.strobe_beats) >= 0 ? Number(cmd.strobe_beats) : 0.5 }); break;
        case "identify": case "identificar": over({ fx: "identify", dur: dur || 6000, color: [255, 255, 255] }); break;
        case "last": case "ultimo": over({ fx: "last", dur: dur || 15000, color: color([255, 255, 255]) }); break;
        default: over({ fx: "unknown", dur: dur || 600, color: [160, 0, 255] });
      }
      // Arranque fuerte: destello del color del efecto que se apaga en `punch` beats (como el ESP32).
      const punch = Number(cmd.punch) || 0;
      if (punch > 0 && fx !== "off" && BACKGROUND.has(fx)) {
        const c = st.base.color && st.base.color.some((v) => v > 0) ? st.base.color : [255, 255, 255];
        st.overlay = { fx: "flash", dur: punch * 60000 / bpm, color: c, boost, start: now, pos, count: targets.length };
      }
    });
    return targets;
  }

  // El `sync` repite el efecto que tiene que estar puesto (`set`, con su número `n`): lo ponen solo las zonas
  // que no lo tienen, por donde va; un número mayor es de un efecto posterior y no se toca. Como el ESP32.
  applyMissing(cmd, now) {
    const fx = String(cmd.set || "").toLowerCase(), n = Number(cmd.n) >>> 0;
    if (!n || !BACKGROUND.has(fx)) return;
    const only = new Set(this.expandZones(cmd.zones).filter((z) => {
      const have = this.zones[z - 1].n || 0;
      return !have || ((n - have) | 0) > 0;
    }));
    if (only.size) { this.recovered++; this.apply({ ...cmd, fx }, now, only); }
  }

  // `sync` (cada compás): BPM y fase reales del deck. Re-alinea los fondos que siguen el beat sin
  // cambiar el efecto ni el color (así no se desfasan aunque cambie el pitch).
  applySync(cmd, now = performance.now()) {
    const bpm = Number(cmd.bpm) || 128, beatMs = 60000 / bpm;
    const anchor = now - (Number(cmd.phase) || 0) * beatMs;
    this.zones.forEach(st => {
      const b = st.base;
      if (["pulse", "alternate", "chase", "wave", "twinkle", "jump", "melody", "kicks"].includes(b.mode)) {
        const beats = Math.round((anchor - b.since) / (60000 / (b.bpm || bpm)));
        b.since = anchor - beats * beatMs;
        b.bpm = bpm;
      }
    });
    this.syncs++;
    return bpm;
  }

  // Mitad de una zona para `alternate`: zones = pares/impares, board = mitad de las tiras de su placa,
  // room = mitad izquierda o derecha de la sala (como el ESP32).
  half(z, split) {
    const o = this.owner[z - 1];
    if (split === "room") return o.cx < 0.5 ? 0 : 1;
    if (split === "board") {
      const board = this.strips[o.strip].board, mine = this.strips.map((s, i) => [s, i]).filter(([s]) => s.board === board);
      return mine.findIndex(([, i]) => i === o.strip) * 2 < mine.length ? 0 : 1;
    }
    return z;
  }

  describeBases(t = (s) => s) {
    const modes = {};
    this.zones.forEach(z => {
      const b = z.base, k = b.color.every(v => v === 0) && b.mode === "solid" ? "apagado" : b.mode;
      modes[k] = (modes[k] || 0) + 1;
    });
    const names = { solid: "color", pulse: "pulso", breathe: "respiración", alternate: "alterno", chase: "persecución",
                    wave: "ola", twinkle: "destellos", melody: "melodía", kicks: "golpes" };
    return Object.entries(modes).map(([k, n]) => `${t(names[k] || k)} ×${n}`).join(" · ");
  }

  // x: posición del LED en la sala (0..1); s: tira; k: LED global.
  baseColor(b, now, x = 0, s = 0, k = 0, t = 0) {
    if (!b) return [0, 0, 0];
    const beatMs = 60000 / (b.bpm || 128);
    if (b.mode === "pulse") {                       // golpe en cada beat que decae
      const ph = ((now - b.since) % beatMs) / beatMs;
      const lo = b.floor >= 0 ? b.floor : 0.25;
      // `strips_pct`: en cada beat late solo ese % de tiras, al azar (mismo azar en todas las placas)
      if (b.stripsPct >= 0 && b.stripsPct < 100) {
        const beat = Math.floor((now - b.since) / beatMs);
        if (hash(s * 12.9898 + beat * 78.233 + 0.51) * 100 >= b.stripsPct) return [0, 0, 0];
      }
      return scale(b.color, lo + (1 - lo) * Math.pow(1 - ph, 3));
    }
    if (b.mode === "breathe") {
      const ph = ((now - b.since) % b.period) / b.period;
      return scale(b.color, 0.15 + 0.85 * (0.5 - 0.5 * Math.cos(ph * 2 * Math.PI)));
    }
    if (b.mode === "alternate") {                   // pares e impares se turnan en cada beat
      const beat = Math.floor((now - b.since) / beatMs);
      const ph = ((now - b.since) % beatMs) / beatMs;
      const mine = ((b.half ?? b.zone) + beat) % 2 === 0;
      // Sin `floor`: la parte que no toca, apagada (pedido del usuario); la que toca baja hasta 35 %
      const lo = b.floor >= 0 ? b.floor : 0.35, off = b.floor >= 0 ? b.floor : 0;
      return mine ? scale(b.color, lo + (1 - lo) * Math.pow(1 - ph, 2)) : scale(b.color2, off);
    }
    if (b.mode === "wave") {                        // ola que recorre la sala: una vuelta cada `beats` beats
      const cycle = beatMs * b.beats;
      const ph = ((now - b.since) % cycle) / cycle;
      const v = 0.5 + 0.5 * Math.sin(2 * Math.PI * (x * 1.5 - ph));
      return mix(scale(b.color2, b.floor >= 0 ? b.floor : 0.25), b.color, Math.pow(v, 2));
    }
    if (b.mode === "melody") {                      // el brillo sigue la melodía; los dos colores se cruzan despacio por la sala
      const beat = (now - b.since) / beatMs, v = melodyLevel(b.levels, beat), lo = b.floor >= 0 ? b.floor : 0.08;
      const w = 0.5 + 0.5 * Math.sin(2 * Math.PI * (x - beat / 16));
      return scale(mix(b.color2, b.color, w), lo + (1 - lo) * v * v);
    }
    if (b.mode === "kicks") {                       // la luz salta en los golpes de verdad (fuera del beat, el otro color)
      const [v, off] = kickLevel(b.levels, (now - b.since) / beatMs), lo = b.floor >= 0 ? b.floor : 0.05;
      return scale(off ? b.color2 : b.color, lo + (1 - lo) * v);
    }
    if (b.mode === "jump") {        // luces fijas que en cada beat saltan a la izquierda y luego a la derecha (prueba)
      const n = Math.floor((now - b.since) / beatMs), ph = ((now - b.since) % beatMs) / beatMs;
      const off = Math.floor(n / 2) * (b.right - b.left) - (n % 2 ? b.left : 0);
      const period = Math.max(1, b.size + b.space), m = (((k - off) % period) + period) % period;
      if (m >= b.size) return scale(b.color2, b.floor >= 0 ? b.floor : 0);
      return scale(b.color, 0.6 + 0.4 * (1 - ph) ** 2);
    }
    if (b.mode === "twinkle") {                     // destellos aleatorios sobre un fondo tenue
      const slot = Math.floor((now - b.since) / (beatMs / 2));
      const ph = ((now - b.since) % (beatMs / 2)) / (beatMs / 2);
      const dens = b.maxPct >= 0 ? Math.min(b.density, b.maxPct / 100) : b.density;   // tope de luces
      const on = hash(k * 7.13 + slot * 1.37) < dens;
      const lo = b.floor >= 0 ? b.floor : 0;          // fondo apagado (pedido del usuario)
      const bg = scale(b.color2, lo * (0.8 + 0.2 * Math.sin((now - b.since) / 900 + k)));
      return on ? mix(bg, b.color, 1 - ph) : bg;
    }
    if (b.mode === "chase") {                       // la luz recorre las zonas, una por paso
      const step = Math.floor((now - b.since) / (beatMs * b.beats));
      const ph = ((now - b.since) % (beatMs * b.beats)) / (beatMs * b.beats);
      const lo = b.floor >= 0 ? b.floor : 0.4, off = b.floor >= 0 ? b.floor : 0;     // resto apagado
      if (b.orbit) {                                // círculo o arco: la luz da vueltas, con estela
        const lap = beatMs * b.beats * b.count, d = ((((now - b.since) % lap) / lap - t) % 1 + 1) % 1;
        return d < 0.25 ? scale(b.color, lo + (1 - lo) * Math.pow(1 - d / 0.25, 2)) : scale(b.color, off);
      }
      return step % b.count === b.pos ? scale(b.color, lo + (1 - lo) * (1 - ph)) : scale(b.color, off);
    }
    return b.color;
  }

  zoneBase(st, now, x, s, k, t = 0) {
    const f = Math.min(1, (now - st.baseAt) / 150);   // fundido de 150 ms entre fondos
    return mix(this.baseColor(st.prevBase, now, x, s, k, t), this.baseColor(st.base, now, x, s, k, t), f);
  }

  // Color del LED i de la zona z (1..), ya con la intensidad máxima (los destellos con la suya).
  ledColor(z, i, now = performance.now()) {
    const st = this.zones[z - 1];
    const master = this.brightness ?? 1;
    const o = st.overlay;
    if (o && (o.fx === "flash" || o.fx === "strobe" || o.fx === "roll") && (now - o.start) / o.dur < 1) {
      const p = (now - o.start) / o.dur;
      const o0 = this.owner[z - 1], x = (o0.a + i + 0.5) / o0.leds, k = o0.k0 + i;
      const b = scale(this.zoneBase(st, now, this.stageX(o0.strip, x), o0.strip, k, x), master);
      const c = scale(o.color, Math.max(master, o.boost ?? this.flash ?? 1));
      if (o.fx === "roll") return scale(c, rollLight(o, now, k));
      if (o.fx === "flash") return mix(b, c, Math.pow(1 - p, 1.6));
      const on = Math.floor((now - o.start) / (1000 / o.hz / 2)) % 2 === 0;
      return on ? c : scale(b, 0.15);
    }
    return scale(this.ledColorRaw(z, i, now), master);
  }

  ledColorRaw(z, i, now) {
    const st = this.zones[z - 1];
    const o0 = this.owner[z - 1], n = o0.n, s = o0.strip;
    const x = (o0.a + i + 0.5) / o0.leds;                    // posición a lo largo de la tira
    const k = o0.k0 + i;                                     // píxel en el conjunto de tiras
    const base = this.zoneBase(st, now, this.stageX(s, x), s, k, x);
    const o = st.overlay;
    if (!o) return base;
    const p = (now - o.start) / o.dur;
    if (p >= 1) { st.overlay = null; return base; }
    if (o.fx === "flash") return mix(base, o.color, Math.pow(1 - p, 1.6));
    if (o.fx === "strobe") {
      const on = Math.floor((now - o.start) / (1000 / o.hz / 2)) % 2 === 0;
      return on ? o.color : scale(base, 0.15);
    }
    if (o.fx === "roll") return scale(o.color, rollLight(o, now, k));
    if (o.fx === "rise") return riseColor(o, now, x);
    if (o.fx === "rainbow") {
      const t = (now - o.start) / 1000 * o.speed;
      const fade = Math.min(1, (1 - p) * 6);
      return mix(base, hsv(k / Math.max(1, this.total) + t, 1, 1), fade);
    }
    if (o.fx === "follow") {        // vueltas constantes, acelera al final sin parpadear (vuelta ≥ 350 ms) y strobe
      const bm = 60000 / (o.bpm || 128), strobeMs = Math.min(o.dur, o.strobeBeats * bm), run = o.dur - strobeMs;
      const e = now - o.start;
      if (e >= run) return Math.floor((e - run) / (bm / 8)) % 2 === 0 ? o.color : [0, 0, 0];
      const t0 = o.beats * bm, t1 = o.endBeats * bm;
      const minLap = 350, acc = Math.min(run, o.accelBeats * bm), flat = run - acc, T1 = Math.max(minLap, t1);
      const laps = e < flat || acc < 1 ? e / t0
        : flat / t0 + (Math.abs(T1 - t0) < 1 ? (e - flat) / t0 : acc / (T1 - t0) * Math.log((t0 + (T1 - t0) * (e - flat) / acc) / t0));
      const d = (((laps % 1) - x) % 1 + 1) % 1;
      return d < 0.3 ? scale(o.color, Math.pow(1 - d / 0.3, 2)) : [0, 0, 0];
    }
    if (o.fx === "identify") {                       // cada zona con su color; el 1.er píxel en blanco
      if (i === 0) return [255, 255, 255];
      return Math.floor((now - o.start) / 400) % 2 === 0 ? PART_RGB[(z - 1) % 8] : scale(base, 0.1);
    }
    if (o.fx === "last") {                           // solo el último punto de la zona, parpadeando
      if (i !== n - 1) return [0, 0, 0];
      return Math.floor((now - o.start) / 300) % 2 === 0 ? o.color : scale(o.color, 0.25);
    }
    if (o.fx === "prebuild") {      // carga: las luces se encienden una a una al azar hasta llenarlo todo
      const th = hash(k * 5.31 + 97) * 0.95;
      if (p < th) return base;
      return mix(base, o.color, (0.35 + 0.65 * p) * Math.min(1, (p - th) / 0.04));
    }
    if (o.fx === "build" || o.fx === "build_light") {   // al ritmo: trozos nuevos en cada beat y todo late
      const bm = 60000 / (o.bpm || 128), nb = Math.max(1, o.dur / bm), b = (now - o.start) / bm;
      const cur = Math.floor(b), ph = b - cur, h = hash(Math.floor(k / 2) * 3.7 + 11);
      if (o.fx === "build_light") {
        if (h >= 0.6 || cur < Math.floor(h / 0.6 * 0.9 * nb)) return base;
        return scale(o.color, (0.15 + 0.3 * p) * (0.7 + 0.3 * (1 - ph) ** 2));
      }
      const th = Math.floor(h * 0.9 * nb);
      if (cur < th) return base;
      const c = scale(o.color, Math.min(1, (0.45 + 0.55 * p) * (0.5 + 0.5 * (1 - ph) ** 2)));
      return cur === th ? mix(c, [255, 255, 255], 0.7 * (1 - ph) ** 2) : c;   // chispazo al encenderse
    }
    return mix(base, o.color, Math.sin(p * Math.PI));
  }

  // Recorre todos los LEDs: cb(tira, led en la tira, zona, [r,g,b] con la intensidad máxima, t).
  forEachLed(now, cb) {
    this.owner.forEach((o, zi) => {
      for (let i = 0; i < o.n; i++) {
        const col = this.ledColor(zi + 1, i, now);
        cb(o.strip, o.a + i, zi + 1, col, (o.a + i + 0.5) / o.leds);
      }
    });
  }
}
