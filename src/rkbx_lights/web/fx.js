// Mixlight — renderizador común de efectos (sin dibujo).
//
// Aplica los comandos de luces (los mismos JSON que recibe el ESP32 por UDP, docs/protocolo_luces.md)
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
function hash(x) { x = Math.sin(x * 12.9898) * 43758.5453; return x - Math.floor(x); }

export const SHAPES = ["line", "arc", "circle", "corner", "rect", "vline"];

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
      z: (Number(s.z) || 0) / w,
    };
    if (Number(s.gap_cm) > 0 && Number(s.segments) > 1) out.gap = Number(s.gap_cm) / 100 / w;
    return out;
  });
  return { strips, aspect: d / w };
}

// x en ‰ → orden de izquierda a derecha (persecución), como el ESP32.
export class LightFx {
  constructor() {
    this.strips = [normStrip({ leds: 14, segments: 3 }, 0, 3), normStrip({ leds: 14, segments: 3 }, 1, 3),
                   normStrip({ leds: 14, segments: 3 }, 2, 3)];
    this.aspect = 0.75;
    this.objects = [];
    this.owner = [];       // una entrada por zona: {strip, seg, a, n, leds, k0, cx}
    this.total = 0;        // píxeles de todas las tiras
    this.zones = [];       // estado de cada zona
    this.brightness = 1;   // 0..1 (ya con la curva del ESP32)
    this.flash = 1;        // intensidad de los destellos (flash, strobe), nunca por debajo de la general
    this.syncs = 0;
    this.lastFx = "";
    this.setLayout(this.strips, this.aspect);
  }

  get zoneCount() { return this.owner.length; }

  // strips/aspect en el formato del comando «layout»; objects (cabina, altavoces) solo para dibujo.
  setLayout(strips, aspect, objects) {
    if (Array.isArray(objects)) this.objects = objects.filter(o => o && (o.kind === "booth" || o.kind === "speaker"));
    const raw = (Array.isArray(strips) ? strips : []).slice(0, 32);
    const ok = raw.map((s, i) => normStrip(s, i, raw.length));
    if (ok.length) this.strips = ok;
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
    const g = this.strips[si], [u, v] = shapeLocal(g, t), r = g.angle * Math.PI / 180;
    return [g.x + Math.cos(r) * u - Math.sin(r) * v, g.y * this.aspect + Math.sin(r) * u + Math.cos(r) * v];
  }
  stageHeight(si, t) { const g = this.strips[si]; return g.z + shapeHeight(g, t); }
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
  apply(cmd, now0 = performance.now()) {
    const fx = String(cmd.fx || "?").toLowerCase();
    this.lastFx = fx;
    if (fx === "sync") { this.applySync(cmd, now0); return null; }
    if (fx === "layout") { this.setLayout(cmd.strips, cmd.aspect); return null; }
    if (fx === "hello") return null;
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
    const rank = new Map([...targets].sort((p, q) => (this.owner[p - 1].cx - this.owner[q - 1].cx) || (p - q))
                                     .map((z, i) => [z, i]));
    // `floor` (0..1): brillo de la parte «apagada» de los efectos rítmicos (sin indicar: el de siempre).
    const floor = cmd.floor === undefined || cmd.floor === null || isNaN(Number(cmd.floor)) ? -1
                  : Math.max(0, Math.min(1, Number(cmd.floor)));
    targets.forEach((z) => {
      const pos = rank.get(z);
      const st = this.zones[z - 1];
      const setBase = (b) => { st.prevBase = st.base; st.base = { ...b, floor, since: now }; st.baseAt = now; st.overlay = null; };
      const over = (o) => { st.overlay = { ...o, start: now, pos, count: targets.length }; };
      // Strobe, subidas y arcoíris ocupan las luces: se apaga el fondo anterior (como el ESP32).
      const clearBase = () => setBase({ mode: "solid", color: [0, 0, 0] });
      switch (fx) {
        case "color": setBase({ mode: "solid", color: color([0, 80, 255]) }); break;
        case "off": setBase({ mode: "solid", color: [0, 0, 0] }); break;
        case "pulse": setBase({ mode: "pulse", color: color([150, 0, 255]), bpm }); break;
        case "breathe": setBase({ mode: "breathe", color: color([0, 80, 255]), period: Number(cmd.period_ms) || 4000 }); break;
        case "alternate": setBase({ mode: "alternate", color: color([150, 0, 255]),
                                    color2: parseColor(cmd.color2, [0, 0, 0]), bpm, zone: z }); break;
        case "chase": setBase({ mode: "chase", color: color([255, 120, 0]), bpm, beats: Number(cmd.beats) || 1,
                                pos, count: targets.length }); break;
        case "wave": setBase({ mode: "wave", color: color([0, 80, 255]), color2: parseColor(cmd.color2, [0, 0, 0]),
                               bpm, beats: Number(cmd.beats) || 4 }); break;
        case "twinkle": setBase({ mode: "twinkle", color: color([0, 80, 255]), color2: parseColor(cmd.color2, [0, 0, 0]),
                                  bpm, density: Number(cmd.density) || 0.15 }); break;
        case "flash": over({ fx, dur: dur || 200, color: color([255, 255, 255]), boost }); break;
        case "strobe": clearBase(); over({ fx, dur: dur || 1000, color: color([255, 255, 255]), hz: Number(cmd.hz || 12), boost }); break;
        case "rainbow": clearBase(); over({ fx, dur: dur || 4000, speed: Number(cmd.speed || 0.5) }); break;
        case "build": clearBase(); over({ fx, dur: dur || 8000, color: color([255, 255, 255]) }); break;
        case "build_light": case "buildlight": clearBase(); over({ fx: "build_light", dur: dur || 8000, color: color([0, 80, 255]) }); break;
        case "prebuild": clearBase(); over({ fx, dur: dur || 16000, color: color([0, 80, 255]) }); break;
        case "identify": case "identificar": over({ fx: "identify", dur: dur || 6000, color: [255, 255, 255] }); break;
        case "last": case "ultimo": over({ fx: "last", dur: dur || 15000, color: color([255, 255, 255]) }); break;
        default: over({ fx: "unknown", dur: dur || 600, color: [160, 0, 255] });
      }
      // Arranque fuerte: destello del color del efecto que se apaga en `punch` beats (como el ESP32).
      const punch = Number(cmd.punch) || 0;
      if (punch > 0 && ["color", "pulse", "breathe", "alternate", "chase", "wave", "twinkle"].includes(fx)) {
        const c = st.base.color && st.base.color.some((v) => v > 0) ? st.base.color : [255, 255, 255];
        st.overlay = { fx: "flash", dur: punch * 60000 / bpm, color: c, boost, start: now, pos, count: targets.length };
      }
    });
    return targets;
  }

  // `sync` (cada compás): BPM y fase reales del deck. Re-alinea los fondos que siguen el beat sin
  // cambiar el efecto ni el color (así no se desfasan aunque cambie el pitch).
  applySync(cmd, now = performance.now()) {
    const bpm = Number(cmd.bpm) || 128, beatMs = 60000 / bpm;
    const anchor = now - (Number(cmd.phase) || 0) * beatMs;
    this.zones.forEach(st => {
      const b = st.base;
      if (["pulse", "alternate", "chase", "wave", "twinkle"].includes(b.mode)) {
        const beats = Math.round((anchor - b.since) / (60000 / (b.bpm || bpm)));
        b.since = anchor - beats * beatMs;
        b.bpm = bpm;
      }
    });
    this.syncs++;
    return bpm;
  }

  describeBases() {
    const modes = {};
    this.zones.forEach(z => {
      const b = z.base, k = b.color.every(v => v === 0) && b.mode === "solid" ? "apagado" : b.mode;
      modes[k] = (modes[k] || 0) + 1;
    });
    const names = { solid: "color", pulse: "pulso", breathe: "respiración", alternate: "alterno", chase: "persecución",
                    wave: "ola", twinkle: "destellos" };
    return Object.entries(modes).map(([k, n]) => `${names[k] || k} ×${n}`).join(" · ");
  }

  // x: posición del LED en la sala (0..1); s: tira; k: LED global.
  baseColor(b, now, x = 0, s = 0, k = 0) {
    if (!b) return [0, 0, 0];
    const beatMs = 60000 / (b.bpm || 128);
    if (b.mode === "pulse") {                       // golpe en cada beat que decae
      const ph = ((now - b.since) % beatMs) / beatMs;
      const lo = b.floor >= 0 ? b.floor : 0.25;
      return scale(b.color, lo + (1 - lo) * Math.pow(1 - ph, 3));
    }
    if (b.mode === "breathe") {
      const ph = ((now - b.since) % b.period) / b.period;
      return scale(b.color, 0.15 + 0.85 * (0.5 - 0.5 * Math.cos(ph * 2 * Math.PI)));
    }
    if (b.mode === "alternate") {                   // pares e impares se turnan en cada beat
      const beat = Math.floor((now - b.since) / beatMs);
      const ph = ((now - b.since) % beatMs) / beatMs;
      const mine = (b.zone + beat) % 2 === 0;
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
    if (b.mode === "twinkle") {                     // destellos aleatorios sobre un fondo tenue
      const slot = Math.floor((now - b.since) / (beatMs / 2));
      const ph = ((now - b.since) % (beatMs / 2)) / (beatMs / 2);
      const on = hash(k * 7.13 + slot * 1.37) < b.density;
      const lo = b.floor >= 0 ? b.floor : 0;          // fondo apagado (pedido del usuario)
      const bg = scale(b.color2, lo * (0.8 + 0.2 * Math.sin((now - b.since) / 900 + k)));
      return on ? mix(bg, b.color, 1 - ph) : bg;
    }
    if (b.mode === "chase") {                       // la luz recorre las zonas, una por paso
      const step = Math.floor((now - b.since) / (beatMs * b.beats));
      const ph = ((now - b.since) % (beatMs * b.beats)) / (beatMs * b.beats);
      const lo = b.floor >= 0 ? b.floor : 0.4, off = b.floor >= 0 ? b.floor : 0;     // resto apagado
      return step % b.count === b.pos ? scale(b.color, lo + (1 - lo) * (1 - ph)) : scale(b.color, off);
    }
    return b.color;
  }

  zoneBase(st, now, x, s, k) {
    const f = Math.min(1, (now - st.baseAt) / 150);   // fundido de 150 ms entre fondos
    return mix(this.baseColor(st.prevBase, now, x, s, k), this.baseColor(st.base, now, x, s, k), f);
  }

  // Color del LED i de la zona z (1..), ya con la intensidad máxima (los destellos con la suya).
  ledColor(z, i, now = performance.now()) {
    const st = this.zones[z - 1];
    const master = this.brightness ?? 1;
    const o = st.overlay;
    if (o && (o.fx === "flash" || o.fx === "strobe") && (now - o.start) / o.dur < 1) {
      const p = (now - o.start) / o.dur;
      const o0 = this.owner[z - 1], x = (o0.a + i + 0.5) / o0.leds, k = o0.k0 + i;
      const b = scale(this.zoneBase(st, now, this.stageX(o0.strip, x), o0.strip, k), master);
      const c = scale(o.color, Math.max(master, o.boost ?? this.flash ?? 1));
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
    const base = this.zoneBase(st, now, this.stageX(s, x), s, k);
    const o = st.overlay;
    if (!o) return base;
    const p = (now - o.start) / o.dur;
    if (p >= 1) { st.overlay = null; return base; }
    if (o.fx === "flash") return mix(base, o.color, Math.pow(1 - p, 1.6));
    if (o.fx === "strobe") {
      const on = Math.floor((now - o.start) / (1000 / o.hz / 2)) % 2 === 0;
      return on ? o.color : scale(base, 0.15);
    }
    if (o.fx === "rainbow") {
      const t = (now - o.start) / 1000 * o.speed;
      const fade = Math.min(1, (1 - p) * 6);
      return mix(base, hsv(k / Math.max(1, this.total) + t, 1, 1), fade);
    }
    if (o.fx === "identify") {                       // cada zona con su color; el 1.er píxel en blanco
      if (i === 0) return [255, 255, 255];
      return Math.floor((now - o.start) / 400) % 2 === 0 ? PART_RGB[(z - 1) % 8] : scale(base, 0.1);
    }
    if (o.fx === "last") {                           // solo el último punto de la zona, parpadeando
      if (i !== n - 1) return [0, 0, 0];
      return Math.floor((now - o.start) / 300) % 2 === 0 ? o.color : scale(o.color, 0.25);
    }
    if (o.fx === "prebuild") {                       // carga: las tiras se van llenando hasta el final
      const edge = 0.06;
      const dim = scale(base, 0.2);
      if (x > p) return dim;
      const lvl = 0.35 + 0.65 * p;
      if (p - x < edge) return mix(scale(o.color, lvl), [255, 255, 255], 0.6 * (1 - (p - x) / edge));
      return mix(dim, o.color, lvl);
    }
    if (o.fx === "build") {          // trozos que se encienden al azar y se van sumando hasta llenarlo todo
      const piece = Math.floor(k / 2), th = hash(piece * 3.7 + 11) * 0.9;
      if (p < th) return base;
      const age = p - th;
      const lvl = Math.min(1, (0.45 + 0.55 * p) * (0.85 + 0.15 * Math.sin((now - o.start) / 60 + piece)));
      const c = scale(o.color, lvl);
      return age < 0.05 ? mix(c, [255, 255, 255], 0.7 * (1 - age / 0.05)) : c;   // chispazo al encenderse
    }
    if (o.fx === "build_light") {    // subida suave: trozos al azar, más tenues, que solo llenan ~60 %
      const piece = Math.floor(k / 2), q = 0.6 * p - hash(piece * 3.7 + 11);
      if (q <= 0) return base;
      return scale(o.color, (0.15 + 0.3 * p) * Math.min(1, q / 0.05));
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
