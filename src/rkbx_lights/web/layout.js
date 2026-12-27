// Mixlight — montaje de las luces en la web (mismas reglas que src/rkbx_lights/layout.py).
//
// El montaje es el JSON de `lights.layout` (config.json): {strips: [...], stage: {width_m, depth_m},
// controllers: [...], objects: [...]}, en metros y fracciones de la sala. Las páginas editan una
// copia y la mandan a `api/layout`, que la normaliza de nuevo (límites, pines) en el PC o la nube.

import { shapeLocal, shapeHeight, stageSize, CM_PER_LED, SHAPES, ledT as ledTg, segBounds } from "./fx.js";
import { LETTERS } from "./letters.js";

// Cada controlador tiene 4 salidas: una tira en cada una, que se puede dividir en partes. Los topes de todo el
// montaje son solo lo que cabe en la memoria del ESP32 (como layout.py).
export const MAX_STRIPS = 4, MAX_SEGMENTS = 8, MAX_LEDS = 1000, MAX_BOARDS = 64, MAX_TOTAL_STRIPS = MAX_BOARDS * MAX_STRIPS,
  MAX_ZONES = MAX_TOTAL_STRIPS * MAX_SEGMENTS;
export const CHANNEL_PINS = [32, 33, 27, 14, 25, 26, 13, 4];
export const SAFE_PINS = [4, 13, 14, 16, 17, 18, 19, 21, 22, 23, 25, 26, 27, 32, 33];
export const OBJECT_SIZE = { booth: [1.6, 0.7], speaker: [0.4, 0.4],
  platform: [4, 4], stairs: [2, 5], truss: [6, 0.6], tree: [3.5, 3.5], pine: [3, 3], plant: [0.9, 0.9], shelf: [1.0, 0.35], bed: [0.9, 1.9], poster: [0.6, 0.02], stack: [3, 1.1], net: [3, 0.1], totem: [6, 0.3], person: [0.6, 0.5],      // decorado: scenery.js
  xmastree: [4, 4], gift: [0.5, 0.5], snowman: [0.85, 0.85], candycane: [0.7, 0.2], stall: [3, 1.8], sleigh: [1.1, 2.2], reindeer: [0.55, 1.3], santa: [0.9, 0.6], bulbs: [8, 0.1],
  house: [8, 3.2], pumpkin: [0.65, 0.65], tomb: [0.75, 1.5], ghost: [1, 1], skeleton: [1, 0.4], deadtree: [4, 4], fence: [3, 0.1], cobweb: [1.8, 0.1], cauldron: [1.1, 1.1] };      // y seasonal.js
// Escenarios de temporada: solo se ofrecen entre esas fechas (mes-día, las dos incluidas), desde un mes
// antes de la fiesta hasta que pasa. Fuera de ellas, ni salen ni se abren con ?stage=…
export const SEASONS = { navidad: ["11-25", "01-06"], halloween: ["10-01", "11-01"] };
export function inSeason(id, day = new Date()) {
  if (!SEASONS[id]) return true;
  const [from, to] = SEASONS[id], d = `${day.getMonth() + 1}`.padStart(2, "0") + "-" + `${day.getDate()}`.padStart(2, "0");
  return from <= to ? from <= d && d <= to : from <= d || d <= to;      // Navidad cruza el año
}
// Un administrador los ve todo el año: el servidor se lo dice a la página con esta etiqueta (mixlight.py).
const ALL_YEAR = typeof document !== "undefined" && !!document.querySelector('meta[name="mixlight-stages"][content="all"]');
// Escenarios de ejemplo de la web de demostración: [id, nombre, archivo en static/].
export const EXAMPLE_STAGES = [["discoteca", "Discoteca", "example_layout.json"], ["club", "Club grande", "example_club.json"],
                               ["rave", "Rave", "example_rave.json"], ["habitacion", "Habitación", "example_room.json"],
                               ["vacia", "Sala vacía", "example_empty.json"],
                               ["navidad", "Navidad", "example_christmas.json"], ["halloween", "Halloween", "example_halloween.json"]].filter(([id]) => ALL_YEAR || inSeason(id));
// Los que tienen luces: la sala vacía (una mesa y dos altavoces) es solo para empezar a montar en el Configurador.
export const LIT_STAGES = EXAMPLE_STAGES.filter(([id]) => id !== "vacia");
export const BOARD_W_M = 0.30, BOARD_H_M = 0.16, ROOM_MARGIN = 0.2;
export const MAX_HEIGHT_M = 20;
export const MAX_GAP_CM = 1000;          // cable entre partes: como mucho 10 m (como layout.py)
export const BOARD_COLORS = ["#4dabf7", "#ffa94d", "#69db7c", "#da77f2"];
export const DEFAULT_BEND = { arc: 180, corner: 90, zigzag: 45 };
export const MOUNTS = ["hook", "tilt15", "tilt30", "tilt45", "tie"];      // cómo se sujeta una tira (layout.py)
export const canMount = (s) => s.shape !== "vline" && s.shape !== "text"; // la vertical va en su base; las letras, de pie
export { SHAPES };

// Escenario elegido en la web (?stage=… o el último de esta pestaña) y su montaje.
export function pickedStage(stages = EXAMPLE_STAGES) {
  let id = new URLSearchParams(location.search).get("stage");
  try { id = id || sessionStorage.getItem("mixlight.stage"); } catch (_) {}
  return stages.some(([k]) => k === id) ? id : stages[0][0];
}
export async function loadStage(id) {
  const ex = EXAMPLE_STAGES.find(([k]) => k === id) || EXAMPLE_STAGES[0];
  const r = await fetch("../static/" + ex[2]);
  if (!r.ok) throw new Error(r.statusText);
  const layout = fillDefaults(await r.json());
  try { sessionStorage.setItem("mixlight.stage", ex[0]); } catch (_) {}
  return layout;
}

export const clone = (o) => JSON.parse(JSON.stringify(o));
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const r4 = (v) => Math.round(v * 10000) / 10000;

// Valores por defecto (como normalize_layout): posición, largo, placas.
export function fillDefaults(layout) {
  const L = layout || {};
  if (!Array.isArray(L.strips)) L.strips = [0, 1, 2].map(() => ({ leds: 14, segments: 1 }));
  const [w, d] = stageSize(L);
  L.stage = { ...L.stage, width_m: w, depth_m: d };      // conserva el ambiente (look, height_m)
  if (!Array.isArray(L.controllers) || !L.controllers.length) L.controllers = [{ name: "Placa 1" }];
  if (!Array.isArray(L.objects)) L.objects = [];
  const n = L.strips.length;
  L.strips.forEach((s, i) => {
    s.leds = clamp(Math.round(Number(s.leds) || 14), 1, MAX_LEDS);
    s.segments = clamp(Math.round(Number(s.segments) || 1), 1, Math.min(MAX_SEGMENTS, s.leds));
    if (s.x === undefined || s.x === null) s.x = 0.5;
    if (s.y === undefined || s.y === null) s.y = (i + 1) / (n + 1);
    s.angle = Number(s.angle) || 0;
    s.reverse = !!s.reverse;
    if (!(Number(s.length_cm) > 0)) s.length_cm = s.leds * CM_PER_LED;
    s.gap_cm = clamp(Number(s.gap_cm) || 0, 0, MAX_GAP_CM);
    if (!s.gap_cm) delete s.gap_cm;
    if (!SHAPES.includes(s.shape)) s.shape = "line";
    if (s.shape === "text") {                           // texto LED: el largo es el del texto (para los efectos, una recta)
      s.text = cleanText(s.text) || "MIX";
      s.length_cm = Math.round(textLengthM(s.text) * 1000) / 10;
      delete s.gap_cm;
    } else delete s.text;
    if (!MOUNTS.includes(s.mount) || !canMount(s)) delete s.mount;
    s.split = clamp(Number(s.split ?? 0.5), 0.05, 0.95);
    s.ratio = clamp(Number(s.ratio ?? 2), 0.1, 10);
    s.z = clamp(Number(s.z) || 0, 0, MAX_HEIGHT_M);
    s.controller = clamp(Math.round(Number(s.controller) || 0), 0, L.controllers.length - 1);
  });
  return spreadStrips(L);
}

// Más tiras que salidas en una placa (montajes de antes): las que sobran, a placas nuevas (layout.py _spread).
export function spreadStrips(L) {
  const used = {};
  let next = L.controllers.length, moved = false;
  L.strips.forEach((s) => {
    if ((used[s.controller] || 0) >= MAX_STRIPS) {
      if ((used[next] || 0) >= MAX_STRIPS) next++;
      if (next >= MAX_BOARDS) return;
      while (L.controllers.length <= next) L.controllers.push({ name: `Placa ${L.controllers.length + 1}` });
      s.controller = next; moved = true;
      s.pin = freePin({ strips: L.strips.filter((x) => x !== s) }, next);
    }
    used[s.controller] = (used[s.controller] || 0) + 1;
  });
  return moved ? sortByBoard(L) : L;
}

// --- texto LED (fuente de rkbx_lights/letters.py) ---------------------------------------------------
const ACCENTS = { "Á": "A", "À": "A", "Ä": "A", "Â": "A", "É": "E", "È": "E", "Ë": "E", "Ê": "E", "Í": "I", "Ì": "I", "Ï": "I",
  "Î": "I", "Ó": "O", "Ò": "O", "Ö": "O", "Ô": "O", "Ú": "U", "Ù": "U", "Ü": "U", "Û": "U", "Ç": "C" };
export function cleanText(t) {
  return [...String(t || "").toUpperCase()].map((c) => ACCENTS[c] || c).filter((c) => c in LETTERS.FONT).join("").slice(0, LETTERS.MAX_CHARS);
}
export const textUnitM = () => LETTERS.LETTER_H_M / LETTERS.GRID_H;
export const textLengthM = (t) => [...(cleanText(t) || "I")].reduce((a, c) => a + LETTERS.ADV[c], 0) * textUnitM();
export const textLetters = (t) => [...cleanText(t)].filter((c) => c !== " ");
// Letras del texto en coordenadas de la tira: u a lo largo (centrado, m) y h hacia arriba (m).
// Devuelve cada carácter con el contorno de su pieza impresa (Archivo Black, el mismo que los STL), dónde
// empieza (u0) y cuáles son sus píxeles [a, b); y la posición de cada píxel (repartidos letra a letra y, dentro
// de cada letra, por el recorrido de sus trazos).
export function textShape(s) {
  const txt = cleanText(s.text), u = textUnitM(), half = textLengthM(txt) / 2;
  let x0 = 0;
  const chars = [...txt].map((c) => { const o = x0; x0 += LETTERS.ADV[c];
    return { c, u0: o * u - half, bridge: (LETTERS.BRIDGE[c] || []).map((e) => e.map((x) => x === null ? null : (o + x) * u - half)), w: LETTERS.ADV[c] * u, outline: LETTERS.OUTLINE[c].map((p) => p.map(([x, y]) => [x * u, y * u])), strokes: LETTERS.FONT[c].map((st) => st.map(([x, y]) => [(o + x) * u - half, y * u])) }; })
    .filter((ch) => ch.c !== " ");
  const leds = [], n = Math.max(1, Number(s.leds) || 1), nl = Math.max(1, chars.length);
  for (let i = 0; i < n; i++) {
    let li = 0;                                         // mismo reparto que las zonas del firmware (segBounds)
    while (li + 1 < nl && Math.floor((li + 1) * n / nl) <= i) li++;
    const a = Math.floor(li * n / nl), b = Math.floor((li + 1) * n / nl);
    const segs = (chars[li] ? chars[li].strokes : []).flatMap((st) => st.slice(1).map((p, j) => [st[j], p]));
    const tot = segs.reduce((acc, [p, q]) => acc + Math.hypot(q[0] - p[0], q[1] - p[1]), 0);
    let d = tot * ((i - a) + 0.5) / Math.max(1, b - a), pt = segs.length ? segs[0][0] : [0, 0];
    for (const [p, q] of segs) {
      const l = Math.hypot(q[0] - p[0], q[1] - p[1]);
      if (d <= l) { pt = [p[0] + (q[0] - p[0]) * d / l, p[1] + (q[1] - p[1]) * d / l]; break; }
      d -= l; pt = q;
    }
    leds.push(pt);
  }
  chars.forEach((ch, i) => { ch.a = Math.floor(i * n / nl); ch.b = Math.floor((i + 1) * n / nl); });
  return { chars, leds, length: 2 * half };
}

export const lengthM = (s) => (Number(s.length_cm) > 0 ? Number(s.length_cm) : (Number(s.leds) || 14) * CM_PER_LED) / 100;
export const bendDeg = (s) => (s.bend === undefined || s.bend === null) ? (DEFAULT_BEND[s.shape] || 0) : Number(s.bend);
export const gapM = (s) => (Number(s.gap_cm) || 0) / 100;
export function geom(s) {
  return { len: lengthM(s), gap: gapM(s), segments: Math.max(1, Number(s.segments) || 1), leds: Math.max(1, Number(s.leds) || 1),
           rev: !!s.reverse, shape: s.shape || "line", bend: bendDeg(s),
           split: Number(s.split ?? 0.5), ratio: Number(s.ratio ?? 2), z: Number(s.z) || 0 };
}

// Punto t (0..1 desde la entrada de datos) de la tira, en metros: [x, y] en planta y altura.
export function stripPoint(s, t, stage) {
  const [u, w] = shapeLocal(geom(s), t), v = s.upright ? 0 : w, a = (Number(s.angle) || 0) * Math.PI / 180;
  return [s.x * stage[0] + Math.cos(a) * u - Math.sin(a) * v, s.y * stage[1] + Math.sin(a) * u + Math.cos(a) * v];
}
// Píxel p (0..leds) → t del recorrido de la tira (con los cables entre partes).
export const ledT = (s, p) => ledTg(geom(s), p);
// Tramos de la tira en t del recorrido: [{kind: "part"|"cable", t0, t1, part}] desde la entrada de datos.
export function pieces(s) {
  const g = geom(s), total = g.len + g.gap * (g.segments - 1) || 1, out = [];
  const at = (p, c) => (p / g.leds * g.len + c * g.gap) / total;
  for (let c = 0; c < g.segments; c++) {
    const [a, b] = segBounds(g, c);
    out.push({ kind: "part", part: c, t0: at(a, c), t1: at(b, c) });
    if (c + 1 < g.segments && g.gap > 0) out.push({ kind: "cable", part: c, t0: at(b, c), t1: at(b, c + 1) });
  }
  return out;
}
// upright (solo web, escenarios de ejemplo): la forma queda de pie, como un círculo colgado en la pared.
export const stripHeight = (s, t) => (Number(s.z) || 0) + (s.upright ? shapeLocal(geom(s), t)[1] : shapeHeight(geom(s), t));

export function boardPos(layout, i) {
  const c = layout.controllers[i] || {}, n = layout.controllers.length;
  if (c.x !== undefined && c.x !== null && c.y !== undefined && c.y !== null) return [c.x, c.y];
  return [(i + 1) / (n + 1), 0.92];
}

// Altura de una placa (m): en el suelo, o colgada en la pared o en el techo (`z`, solo en la web).
export const boardHeight = (layout, i) => Number((layout.controllers[i] || {}).z) || 0;

// Cable de la placa a la entrada de datos de una tira, en cm: a lo largo, a lo ancho y hacia arriba o hacia
// abajo, como va un cable por paredes y techo. Con esto cobra el cable la tienda (`wire_cm`).
export function wireCm(layout, i) {
  const s = layout.strips[i], st = stageSize(layout), n = layout.controllers.length, c = Number(s.controller) || 0;
  const k = c >= 0 && c < n ? c : 0, [bx, by] = boardPos(layout, k), [x, y] = stripPoint(s, 0, st);
  return Math.round((Math.abs(x - bx * st[0]) + Math.abs(y - by * st[1])
    + Math.abs(Math.max(0, stripHeight(s, 0)) - boardHeight(layout, k))) * 100);
}

// Límite de cable de cada tira (decisión del usuario, 25 diciembre 2026): `max_m` de cable de verdad, con el
// `spare_pct` de margen. Los que mandan son los de la tienda (`shop/options`); estos, mientras no llegan.
export const CABLE = { max_m: 5, spare_pct: 15 };
export const cableM = (cm, c = CABLE) => Math.ceil(cm / 100 * (1 + c.spare_pct / 100) * 10 - 1e-6) / 10;
// El que une las partes de la tira también cuenta (25 diciembre 2026): la corriente pasa por los dos.
export const partsCableM = (s) => (s.shape === "text" ? 0 : gapM(s) * (Math.max(1, Number(s.segments) || 1) - 1));
export const needM = (layout, i, c = CABLE) => Math.round((cableM(wireCm(layout, i), c) + partsCableM(layout.strips[i])) * 100) / 100;
export const farStrips = (layout, c = CABLE) => layout.strips.map((_, i) => i).filter(i => needM(layout, i, c) > c.max_m + 1e-9);

// Lleva la placa `b` al sitio más cercano desde el que llega a todas sus tiras; si desde su altura no puede,
// la sube. Devuelve false, sin moverla, si no hay ninguno (sus tiras están demasiado separadas).
export function bringBoard(layout, b, c = CABLE) {
  const st = stageSize(layout), ins = layout.strips.filter(s => (Number(s.controller) || 0) === b)
    .map(s => [...stripPoint(s, 0, st), Math.max(0, stripHeight(s, 0)), partsCableM(s)]);
  if (!ins.length) return true;
  const p0 = boardPos(layout, b), x0 = p0[0] * st[0], y0 = p0[1] * st[1], z0 = boardHeight(layout, b);
  const fits = (x, y, z) => ins.every(p => cableM(Math.round((Math.abs(p[0] - x) + Math.abs(p[1] - y) + Math.abs(p[2] - z)) * 100), c) + p[3] <= c.max_m + 1e-9);
  if (fits(x0, y0, z0)) return true;
  const range = (k, v, max) => [Math.max(0, Math.min(v, ...ins.map(p => p[k]))), Math.min(max, Math.max(v, ...ins.map(p => p[k])))];
  const [xa, xb] = range(0, x0, st[0]), [ya, yb] = range(1, y0, st[1]), hs = ins.map(p => p[2]);
  for (const z of [z0, Math.round((Math.min(...hs) + Math.max(...hs)) * 10) / 20]) {
    let best = null;
    for (let x = xa; x <= xb + 1e-9; x += 0.1) for (let y = ya; y <= yb + 1e-9; y += 0.1) {
      const far = z === z0 ? Math.abs(x - x0) + Math.abs(y - y0)            // colgada: junto a una de sus tiras, no en el aire
        : Math.min(...ins.map(p => Math.abs(x - p[0]) + Math.abs(y - p[1])));
      if ((!best || far < best[0]) && fits(x, y, z)) best = [far, x, y];
    }
    if (!best) continue;
    const it = layout.controllers[b];
    it.x = Math.round(best[1] / st[0] * 10000) / 10000;
    it.y = Math.round(best[2] / st[1] * 10000) / 10000;
    if (z !== z0) it.z = z;
    return true;
  }
  return false;
}

export function objectSize(o) {
  const [dw, dd] = OBJECT_SIZE[o.kind] || [0.5, 0.5];
  return [Number(o.width_m) || dw, Number(o.depth_m) || dd];
}
export function objectCorners(o, stage) {
  const [w, d] = objectSize(o), a = (Number(o.angle) || 0) * Math.PI / 180, ca = Math.cos(a), sa = Math.sin(a);
  const cx = o.x * stage[0], cy = o.y * stage[1];
  return [[-w / 2, -d / 2], [w / 2, -d / 2], [w / 2, d / 2], [-w / 2, d / 2]].map(([u, v]) => [cx + ca * u - sa * v, cy + sa * u + ca * v]);
}

// --- elementos del escenario: ["strip", i] · ["board", i] · ["object", i] ------------------------
export function items(layout) {
  return [...layout.strips.map((_, i) => ["strip", i]), ...layout.controllers.map((_, i) => ["board", i]),
          ...layout.objects.map((_, i) => ["object", i])];
}
export function centerOf(layout, kind, i) {
  const st = stageSize(layout);
  if (kind === "board") { const [x, y] = boardPos(layout, i); return [x * st[0], y * st[1]]; }
  const it = kind === "strip" ? layout.strips[i] : layout.objects[i];
  return [it.x * st[0], it.y * st[1]];
}
export function moveTo(layout, kind, i, cx, cy) {
  const st = stageSize(layout);
  const it = kind === "board" ? layout.controllers[i] : kind === "strip" ? layout.strips[i] : layout.objects[i];
  it.x = r4(cx / st[0]); it.y = r4(cy / st[1]);
}
export function bbox(layout, kind, i) {
  const st = stageSize(layout);
  let pts;
  if (kind === "board") {
    const [cx, cy] = centerOf(layout, "board", i);
    return [cx - BOARD_W_M / 2, cy - BOARD_H_M / 2, cx + BOARD_W_M / 2, cy + BOARD_H_M / 2];
  }
  if (kind === "object") pts = objectCorners(layout.objects[i], st);
  else pts = Array.from({ length: 65 }, (_, k) => stripPoint(layout.strips[i], k / 64, st));
  const xs = pts.map(p => p[0]), ys = pts.map(p => p[1]);
  return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
}

// Igual que layout.py room_to_fit: [dx, dy, ancho, fondo] o null si todo cabe. La sala solo crece.
export function roomToFit(boxes, stage, margin = ROOM_MARGIN) {
  if (!boxes.length) return null;
  const [w, d] = stage;
  const l = Math.min(...boxes.map(b => b[0])), t = Math.min(...boxes.map(b => b[1]));
  const r = Math.max(...boxes.map(b => b[2])), btm = Math.max(...boxes.map(b => b[3]));
  const dx = l < 0 ? margin - l : 0, dy = t < 0 ? margin - t : 0;
  const nw = Math.max(w + dx, r > w ? r + dx + margin : 0), nd = Math.max(d + dy, btm > d ? btm + dy + margin : 0);
  if (dx === 0 && dy === 0 && nw <= w + 1e-6 && nd <= d + 1e-6) return null;
  return [dx, dy, Math.ceil(nw * 10 - 1e-6) / 10, Math.ceil(nd * 10 - 1e-6) / 10];
}

// Igual que layout.py align_offsets.
export function alignOffsets(boxes, mode, stage) {
  if (!boxes.length) return [];
  let l, t, r, b;
  if (boxes.length === 1) [l, t, r, b] = [0, 0, stage[0], stage[1]];
  else {
    l = Math.min(...boxes.map(x => x[0])); t = Math.min(...boxes.map(x => x[1]));
    r = Math.max(...boxes.map(x => x[2])); b = Math.max(...boxes.map(x => x[3]));
  }
  return boxes.map(([bl, bt, br, bb]) => {
    let dx = 0, dy = 0;
    if (mode === "left") dx = l - bl;
    else if (mode === "right") dx = r - br;
    else if (mode === "hcenter") dx = (l + r) / 2 - (bl + br) / 2;
    else if (mode === "top") dy = t - bt;
    else if (mode === "bottom") dy = b - bb;
    else if (mode === "vcenter") dy = (t + b) / 2 - (bt + bb) / 2;
    return [dx, dy];
  });
}

// La sala crece (y se corre) para que quepa todo. Devuelve true si cambió.
export function growRoom(layout) {
  const its = items(layout);
  const fit = roomToFit(its.map(k => bbox(layout, ...k)), stageSize(layout));
  if (!fit) return false;
  const [sx, sy, nw, nd] = fit;
  const centers = its.map(k => [k, centerOf(layout, ...k)]);
  layout.stage = { ...layout.stage, width_m: nw, depth_m: nd };
  centers.forEach(([k, [cx, cy]]) => moveTo(layout, ...k, cx + sx, cy + sy));
  return true;
}

// Cambia el tamaño de la sala sin mover nada (cada cosa sigue en sus metros); nunca más pequeña
// que lo que hay dentro.
export function setRoom(layout, w, d) {
  const its = items(layout), centers = its.map(k => [k, centerOf(layout, ...k)]);
  layout.stage = { ...layout.stage, width_m: Math.max(0.5, w), depth_m: Math.max(0.5, d) };
  centers.forEach(([k, [cx, cy]]) => moveTo(layout, ...k, cx, cy));
  growRoom(layout);
}

export function align(layout, sel, mode) {
  if (!sel.length) return;
  const boxes = sel.map(k => bbox(layout, ...k));
  alignOffsets(boxes, mode, stageSize(layout)).forEach(([dx, dy], j) => {
    const [cx, cy] = centerOf(layout, ...sel[j]);
    moveTo(layout, ...sel[j], cx + dx, cy + dy);
  });
  growRoom(layout);
}

// --- zonas y placas -----------------------------------------------------------------------------
// Las tiras van ordenadas por placa (así se numeran las zonas). Orden estable.
export function sortByBoard(layout) {
  layout.strips = layout.strips.map((s, i) => [s, i]).sort((a, b) => (a[0].controller || 0) - (b[0].controller || 0) || a[1] - b[1]).map(x => x[0]);
  return layout;
}
export function firstZone(layout, index) {
  return 1 + layout.strips.slice(0, index).reduce((n, s) => n + s.segments, 0);
}
export const totalZones = (layout) => layout.strips.reduce((n, s) => n + s.segments, 0);
export const stripsOnBoard = (layout, b) => layout.strips.filter(s => (s.controller || 0) === b).length;

// Pines que usan las otras tiras de la misma placa.
export function takenPins(layout, index) {
  const b = layout.strips[index].controller || 0;
  return new Set(layout.strips.filter((s, i) => i !== index && (s.controller || 0) === b).map(s => s.pin));
}
// Pin libre para una tira nueva de la placa `board` (como _fix_pins).
export function freePin(layout, board) {
  const used = new Set(layout.strips.filter(s => (s.controller || 0) === board).map(s => s.pin));
  const order = [...CHANNEL_PINS, ...SAFE_PINS.filter(p => !CHANNEL_PINS.includes(p))];
  return order.find(p => !used.has(p));
}

// Cambiar pines o el nº de tiras de una placa obliga a reiniciarla (layout.py needs_restart).
export function needsRestart(oldL, newL) {
  const key = (L) => JSON.stringify(L.strips.map(s => [s.controller || 0, s.pin]));
  return key(oldL) !== key(newL);
}

// «Buscar placas»: para cada identificador encontrado, a qué placa va (índice), "new" o null
// (layout.py suggest_assignment).
export function suggestAssignment(controllers, ids) {
  const free = controllers.map((c, i) => [c, i]).filter(([c]) => !c.id).map(([, i]) => i);
  let room = MAX_BOARDS - controllers.length;
  return ids.map(bid => {
    const known = controllers.findIndex(c => c.id === bid);
    if (known >= 0) return known;
    if (free.length) return free.shift();
    if (room > 0) { room--; return "new"; }
    return null;
  });
}
export function applyAssignment(controllers, pairs, newName) {
  let out = controllers.map(c => ({ ...c }));
  pairs.forEach(([bid, target]) => {
    if (target === null || target === undefined || target === "") return;
    out = out.map(c => (c.id === bid ? { ...c, id: undefined } : c));
    if (target === "new") {
      if (out.length >= MAX_BOARDS) return;
      out.push({ name: newName(out.length + 1), id: bid });
    } else if (out[target]) out[target].id = bid;
  });
  out.forEach(c => { if (!c.id) delete c.id; });
  return out;
}

// Puntos de luz de una tira a partir de su largo y los LEDs por metro. En WS2811 de 12 V cada
// chip controla 3 LEDs: 3 LEDs = 1 punto de luz.
export function pointsFromLength(lengthCm, ledsPerM, ledsPerPoint = 3) {
  const leds = Math.round(Number(lengthCm) / 100 * Number(ledsPerM));
  return Math.max(1, Math.min(MAX_LEDS, Math.round(leds / Math.max(1, ledsPerPoint))));
}
